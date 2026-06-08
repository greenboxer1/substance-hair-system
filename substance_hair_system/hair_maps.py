"""Procedural texture-space hair generation for Substance Hair System.

The module intentionally avoids Painter and Qt imports so it can be tested from a
regular Python interpreter. Image loading is handled by the Painter UI module;
this core consumes plain byte arrays and writes uncompressed TGA files.
"""

from __future__ import annotations

from dataclasses import dataclass
import bisect
import math
import os
import random
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

Color = Tuple[int, int, int]
MapBytes = List[int]


@dataclass(frozen=True)
class HairLayer:
    """One procedural stratum of hair strands."""

    name: str
    color: Color
    density_scale: float
    length_scale: float
    width: float
    opacity: float
    height_scale: float


@dataclass(frozen=True)
class HairSettings:
    """Artist-facing generation parameters."""

    width: int = 2048
    height: int = 2048
    density: float = 0.42
    length: float = 96.0
    layer_count: int = 5
    strand_width: float = 1.35
    color_root: Color = (34, 23, 15)
    color_mid: Color = (78, 52, 31)
    color_tip: Color = (145, 112, 72)
    color_variation: float = 0.22
    height_strength: float = 0.55
    roughness_base: float = 0.62
    roughness_variation: float = 0.22
    flow_strength: float = 1.0
    temple_shortening: float = 0.45
    crown_length_boost: float = 0.35
    seed: int = 1337


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(a: Color, b: Color, t: float) -> Color:
    return (
        int(round(lerp(a[0], b[0], t))),
        int(round(lerp(a[1], b[1], t))),
        int(round(lerp(a[2], b[2], t))),
    )


def build_default_layers(settings: HairSettings) -> List[HairLayer]:
    """Create undercoat/mid/highlight layers from high-level settings."""

    count = max(1, settings.layer_count)
    layers: List[HairLayer] = []
    for index in range(count):
        t = index / max(1, count - 1)
        if t < 0.5:
            color = lerp_color(settings.color_root, settings.color_mid, t * 2.0)
        else:
            color = lerp_color(settings.color_mid, settings.color_tip, (t - 0.5) * 2.0)

        density_scale = lerp(1.45, 0.42, t)
        length_scale = lerp(0.68, 1.22, t)
        width = max(0.65, settings.strand_width * lerp(1.45, 0.65, t))
        opacity = lerp(0.72, 0.42, t)
        height_scale = lerp(0.55, 1.0, t)
        layers.append(
            HairLayer(
                name=f"Hair Layer {index + 1}",
                color=color,
                density_scale=density_scale,
                length_scale=length_scale,
                width=width,
                opacity=opacity,
                height_scale=height_scale,
            )
        )
    return layers


def make_demo_mask(width: int, height: int) -> MapBytes:
    """Create an oval scalp mask for tests and demos."""

    cx = width * 0.5
    cy = height * 0.46
    rx = width * 0.34
    ry = height * 0.28
    result = [0] * (width * height)
    for y in range(height):
        for x in range(width):
            dx = (x - cx) / rx
            dy = (y - cy) / ry
            d = dx * dx + dy * dy
            edge = clamp((1.0 - d) * 5.0, 0.0, 1.0)
            result[y * width + x] = int(edge * 255)
    return result


def normalize_mask(mask: Sequence[int], width: int, height: int) -> MapBytes:
    expected = width * height
    if len(mask) != expected:
        raise ValueError(f"Mask has {len(mask)} samples, expected {expected}.")
    return [int(clamp(v, 0, 255)) for v in mask]


def _sample_control(control: Optional[Sequence[int]], width: int, height: int, x: float, y: float, default: float = 1.0) -> float:
    if control is None:
        return default
    ix = int(clamp(round(x), 0, width - 1))
    iy = int(clamp(round(y), 0, height - 1))
    return control[iy * width + ix] / 255.0


def _sample_mask(mask: Sequence[int], width: int, height: int, x: float, y: float) -> float:
    ix = int(clamp(round(x), 0, width - 1))
    iy = int(clamp(round(y), 0, height - 1))
    return mask[iy * width + ix] / 255.0


def _default_flow(width: int, height: int, x: float, y: float) -> Tuple[float, float]:
    crown_x = width * 0.50
    crown_y = height * 0.33
    vx = x - crown_x
    vy = y - crown_y
    length = math.hypot(vx, vy)
    if length < 0.001:
        return 0.0, 1.0
    swirl = 0.28
    nx = vx / length
    ny = vy / length
    tx = -ny * swirl + nx
    ty = nx * swirl + ny
    t_len = math.hypot(tx, ty)
    return tx / t_len, ty / t_len


def _sample_flow(
    flow_rg: Optional[Sequence[Tuple[int, int]]],
    flow_angle: Optional[Sequence[int]],
    width: int,
    height: int,
    x: float,
    y: float,
    flow_strength: float,
) -> Tuple[float, float]:
    if flow_angle is not None:
        angle_value = _sample_control(flow_angle, width, height, x, y, 0.5)
        angle = angle_value * math.pi * 2.0 - math.pi
        fx = math.cos(angle)
        fy = math.sin(angle)
        dx, dy = _default_flow(width, height, x, y)
        mix = clamp(flow_strength, 0.0, 1.0)
        vx = lerp(dx, fx, mix)
        vy = lerp(dy, fy, mix)
        mixed_len = math.hypot(vx, vy)
        if mixed_len > 0.001:
            return vx / mixed_len, vy / mixed_len
    if flow_rg:
        ix = int(clamp(round(x), 0, width - 1))
        iy = int(clamp(round(y), 0, height - 1))
        r, g = flow_rg[iy * width + ix]
        vx = (r / 255.0) * 2.0 - 1.0
        vy = (g / 255.0) * 2.0 - 1.0
        length = math.hypot(vx, vy)
        if length > 0.001:
            fx, fy = vx / length, vy / length
            dx, dy = _default_flow(width, height, x, y)
            mix = clamp(flow_strength, 0.0, 1.0)
            vx = lerp(dx, fx, mix)
            vy = lerp(dy, fy, mix)
            mixed_len = math.hypot(vx, vy)
            return vx / mixed_len, vy / mixed_len
    return _default_flow(width, height, x, y)


def _angle_to_byte(dx: float, dy: float) -> int:
    angle = math.atan2(dy, dx)
    normalized = (angle + math.pi) / (math.pi * 2.0)
    return int(clamp(round(normalized * 255.0), 0, 255))


def _jitter_color(color: Color, variation: float, rng: random.Random) -> Color:
    amount = rng.uniform(-variation, variation)
    return tuple(int(clamp(c * (1.0 + amount), 0, 255)) for c in color)  # type: ignore[return-value]


def _blend_rgb(buffer: MapBytes, width: int, height: int, x: int, y: int, color: Color, alpha: float) -> None:
    if x < 0 or y < 0 or x >= width or y >= height:
        return
    base = (y * width + x) * 3
    a = clamp(alpha, 0.0, 1.0)
    buffer[base] = int(lerp(buffer[base], color[0], a))
    buffer[base + 1] = int(lerp(buffer[base + 1], color[1], a))
    buffer[base + 2] = int(lerp(buffer[base + 2], color[2], a))


def _max_gray(buffer: MapBytes, width: int, height: int, x: int, y: int, value: int) -> None:
    if x < 0 or y < 0 or x >= width or y >= height:
        return
    index = y * width + x
    buffer[index] = max(buffer[index], int(clamp(value, 0, 255)))


def _paint_disc_rgb(buffer: MapBytes, width: int, height: int, x: float, y: float, radius: float, color: Color, alpha: float) -> None:
    min_x = int(math.floor(x - radius))
    max_x = int(math.ceil(x + radius))
    min_y = int(math.floor(y - radius))
    max_y = int(math.ceil(y + radius))
    rr = max(0.001, radius * radius)
    for py in range(min_y, max_y + 1):
        for px in range(min_x, max_x + 1):
            d = ((px - x) * (px - x) + (py - y) * (py - y)) / rr
            if d <= 1.0:
                _blend_rgb(buffer, width, height, px, py, color, alpha * (1.0 - d * 0.65))


def _paint_disc_gray(buffer: MapBytes, width: int, height: int, x: float, y: float, radius: float, value: int) -> None:
    min_x = int(math.floor(x - radius))
    max_x = int(math.ceil(x + radius))
    min_y = int(math.floor(y - radius))
    max_y = int(math.ceil(y + radius))
    rr = max(0.001, radius * radius)
    for py in range(min_y, max_y + 1):
        for px in range(min_x, max_x + 1):
            d = ((px - x) * (px - x) + (py - y) * (py - y)) / rr
            if d <= 1.0:
                _max_gray(buffer, width, height, px, py, int(value * (1.0 - d * 0.5)))


def _paint_strand(
    basecolor: MapBytes,
    height_map: MapBytes,
    roughness: MapBytes,
    angle_map: MapBytes,
    mask: Sequence[int],
    flow_rg: Optional[Sequence[Tuple[int, int]]],
    width: int,
    height: int,
    start_x: float,
    start_y: float,
    layer: HairLayer,
    settings: HairSettings,
    rng: random.Random,
    length_map: Optional[Sequence[int]] = None,
    flow_angle: Optional[Sequence[int]] = None,
) -> None:
    length_control = _sample_control(length_map, width, height, start_x, start_y, 1.0)
    top_bias = 1.0 + settings.crown_length_boost * (1.0 - clamp(start_y / max(1, height - 1), 0.0, 1.0))
    side_distance = abs((start_x / max(1, width - 1)) - 0.5) * 2.0
    temple_bias = 1.0 - settings.temple_shortening * clamp(side_distance, 0.0, 1.0)
    length_bias = clamp(length_control * top_bias * temple_bias, 0.08, 2.0)
    strand_length = max(2.0, settings.length * layer.length_scale * length_bias * rng.uniform(0.45, 1.25))
    steps = max(2, int(strand_length / 1.7))
    x = start_x
    y = start_y
    color = _jitter_color(layer.color, settings.color_variation, rng)
    direction_bias = rng.uniform(-0.18, 0.18)

    for step in range(steps):
        t = step / max(1, steps - 1)
        mask_value = _sample_mask(mask, width, height, x, y)
        if mask_value <= 0.01:
            break
        dx, dy = _sample_flow(flow_rg, flow_angle, width, height, x, y, settings.flow_strength)
        ca = math.cos(direction_bias)
        sa = math.sin(direction_bias)
        rdx = dx * ca - dy * sa
        rdy = dx * sa + dy * ca
        taper = (1.0 - t) ** 0.72
        radius = max(0.35, layer.width * taper)
        alpha = layer.opacity * mask_value * (0.35 + 0.65 * taper)
        height_value = int(255.0 * settings.height_strength * layer.height_scale * taper * mask_value)
        rough_value = int(255.0 * clamp(settings.roughness_base + rng.uniform(-settings.roughness_variation, settings.roughness_variation), 0.05, 0.95))
        angle_value = _angle_to_byte(rdx, rdy)

        _paint_disc_rgb(basecolor, width, height, x, y, radius, color, alpha)
        _paint_disc_gray(height_map, width, height, x, y, radius, height_value)
        _paint_disc_gray(roughness, width, height, x, y, radius, rough_value)
        _paint_disc_gray(angle_map, width, height, x, y, radius, angle_value)

        x += rdx * 1.55 + rng.uniform(-0.22, 0.22)
        y += rdy * 1.55 + rng.uniform(-0.22, 0.22)


def _weighted_seed_points(mask: Sequence[int], width: int, height: int, count: int, rng: random.Random) -> Iterable[Tuple[float, float]]:
    cumulative: List[int] = []
    indices: List[int] = []
    total = 0
    for index, value in enumerate(mask):
        if value > 0:
            total += int(value)
            indices.append(index)
            cumulative.append(total)
    if not indices:
        return []

    points: List[Tuple[float, float]] = []
    for _ in range(count):
        pick = rng.randint(1, total)
        selected = indices[bisect.bisect_left(cumulative, pick)]
        y = selected // width
        x = selected - y * width
        points.append((x + rng.random() - 0.5, y + rng.random() - 0.5))
    return points


def _default_length_map(mask: Sequence[int], width: int, height: int, settings: HairSettings) -> MapBytes:
    result: MapBytes = [0] * (width * height)
    for y in range(height):
        top = 1.0 - clamp(y / max(1, height - 1), 0.0, 1.0)
        for x in range(width):
            side = abs((x / max(1, width - 1)) - 0.5) * 2.0
            bias = (1.0 + settings.crown_length_boost * top) * (1.0 - settings.temple_shortening * side)
            value = clamp(bias, 0.0, 1.0) * (mask[y * width + x] / 255.0)
            result[y * width + x] = int(value * 255.0)
    return result


def generate_hair_maps(
    mask: Sequence[int],
    settings: HairSettings,
    flow_rg: Optional[Sequence[Tuple[int, int]]] = None,
    layers: Optional[Sequence[HairLayer]] = None,
    length_map: Optional[Sequence[int]] = None,
    density_map: Optional[Sequence[int]] = None,
    presence_map: Optional[Sequence[int]] = None,
    flow_angle_map: Optional[Sequence[int]] = None,
) -> Dict[str, MapBytes]:
    """Generate hair material maps from painted presence/length/density controls."""

    width = settings.width
    height = settings.height
    clean_mask = normalize_mask(mask, width, height)
    if presence_map is not None:
        presence = normalize_mask(presence_map, width, height)
        clean_mask = [int((a / 255.0) * (b / 255.0) * 255.0) for a, b in zip(clean_mask, presence)]
    resolved_length = normalize_mask(length_map, width, height) if length_map is not None else _default_length_map(clean_mask, width, height, settings)
    resolved_density = normalize_mask(density_map, width, height) if density_map is not None else [255] * (width * height)
    weighted_mask = [int((m / 255.0) * (d / 255.0) * 255.0) for m, d in zip(clean_mask, resolved_density)]
    resolved_flow_angle = normalize_mask(flow_angle_map, width, height) if flow_angle_map is not None else None
    if flow_rg and len(flow_rg) != width * height:
        raise ValueError(f"Flow map has {len(flow_rg)} samples, expected {width * height}.")

    base = [0] * (width * height * 3)
    height_map = [0] * (width * height)
    roughness = [int(settings.roughness_base * 255)] * (width * height)
    angle_map = [128] * (width * height)
    rng = random.Random(settings.seed)
    active_layers = list(layers or build_default_layers(settings))

    mask_coverage = sum(weighted_mask) / (255.0 * width * height)
    base_particles = int(width * height * clamp(settings.density, 0.0, 1.0) * 0.010 * max(0.05, mask_coverage))
    base_particles = max(16, base_particles)

    for layer_index, layer in enumerate(active_layers):
        layer_rng = random.Random(settings.seed + layer_index * 7919)
        particle_count = max(1, int(base_particles * layer.density_scale))
        for sx, sy in _weighted_seed_points(weighted_mask, width, height, particle_count, layer_rng):
            _paint_strand(
                base,
                height_map,
                roughness,
                angle_map,
                clean_mask,
                flow_rg,
                width,
                height,
                sx,
                sy,
                layer,
                settings,
                layer_rng,
                resolved_length,
                resolved_flow_angle,
            )

    for i, alpha in enumerate(clean_mask):
        if alpha == 0:
            rgb = i * 3
            base[rgb] = base[rgb + 1] = base[rgb + 2] = 0
            height_map[i] = 0
            roughness[i] = 0
            angle_map[i] = 128

    return {
        "basecolor": base,
        "height": height_map,
        "roughness": roughness,
        "anisotropy_angle": angle_map,
        "opacity": clean_mask,
        "mask": clean_mask,
        "length_control": resolved_length,
        "density_control": resolved_density,
        "hair_presence": clean_mask,
    }


def write_tga(path: str, width: int, height: int, data: Sequence[int], channels: int) -> None:
    """Write an uncompressed 8-bit grayscale or 24-bit RGB TGA file."""

    if channels not in (1, 3):
        raise ValueError("TGA writer supports 1 or 3 channels.")
    expected = width * height * channels
    if len(data) != expected:
        raise ValueError(f"TGA data has {len(data)} samples, expected {expected}.")

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    image_type = 3 if channels == 1 else 2
    pixel_depth = 8 if channels == 1 else 24
    descriptor = 0x20
    header = bytearray(18)
    header[2] = image_type
    header[12] = width & 0xFF
    header[13] = (width >> 8) & 0xFF
    header[14] = height & 0xFF
    header[15] = (height >> 8) & 0xFF
    header[16] = pixel_depth
    header[17] = descriptor

    with open(path, "wb") as handle:
        handle.write(header)
        if channels == 1:
            handle.write(bytes(int(clamp(v, 0, 255)) for v in data))
        else:
            # TGA stores RGB pixels in BGR byte order.
            bgr = bytearray(expected)
            for index in range(0, expected, 3):
                bgr[index] = int(clamp(data[index + 2], 0, 255))
                bgr[index + 1] = int(clamp(data[index + 1], 0, 255))
                bgr[index + 2] = int(clamp(data[index], 0, 255))
            handle.write(bgr)


def write_generated_maps(output_dir: str, prefix: str, width: int, height: int, maps: Dict[str, MapBytes]) -> Dict[str, str]:
    """Write all generated maps to disk and return map-name to path."""

    output: Dict[str, str] = {}
    for name, data in maps.items():
        path = os.path.join(output_dir, f"{prefix}_{name}.tga")
        write_tga(path, width, height, data, 3 if name == "basecolor" else 1)
        output[name] = path
    return output
