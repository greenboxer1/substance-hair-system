// Substance Hair System - orientation-aware scalp hair viewport shader.
// Assign the generated maps to Base Color, Roughness, and Anisotropy Angle
// channels. Set Anisotropy Level above zero for visible directional highlights.

import lib-pbr.glsl
import lib-pbr-aniso.glsl

//: metadata {
//:   "mdl":"mdl::alg::materials::skin_metallic_roughness::skin_metallic_roughness"
//: }

//: param auto channel_basecolor
uniform SamplerSparse basecolor_tex;
//: param auto channel_roughness
uniform SamplerSparse roughness_tex;
//: param auto channel_specularlevel
uniform SamplerSparse specularlevel_tex;
//: param auto channel_anisotropylevel
uniform SamplerSparse anisotropylevel_tex;
//: param auto channel_anisotropyangle
uniform SamplerSparse anisotropyangle_tex;

//: param custom { "default": 0.65, "label": "Fallback Anisotropy", "min": 0.0, "max": 0.95 }
uniform float fallback_anisotropy;

void shade(V2F inputs) {
  vec3 baseColor = getBaseColor(basecolor_tex, inputs.sparse_coord);
  float roughness = getRoughness(roughness_tex, inputs.sparse_coord);
  float specularLevel = getSpecularLevel(specularlevel_tex, inputs.sparse_coord);
  float anisoLevel = max(getAnisotropyLevel(anisotropylevel_tex, inputs.sparse_coord), fallback_anisotropy);
  float anisoAngle = getAnisotropyAngle(anisotropyangle_tex, inputs.sparse_coord);

  vec3 diffColor = generateDiffuseColor(baseColor, 0.0);
  vec3 specColor = generateSpecularColor(specularLevel, baseColor, 0.0);
  float occlusion = getAO(inputs.sparse_coord) * getShadowFactor();
  float specOcclusion = specularOcclusionCorrection(occlusion, 0.0, roughness);

  LocalVectors vectors = computeLocalFrame(inputs);
  vec3 rotatedTangent = normalize(cos(anisoAngle) * vectors.tangent + sin(anisoAngle) * vectors.bitangent);
  vec3 rotatedBitangent = normalize(-sin(anisoAngle) * vectors.tangent + cos(anisoAngle) * vectors.bitangent);
  vectors.tangent = rotatedTangent;
  vectors.bitangent = rotatedBitangent;

  vec2 anisotropicRoughness = generateAnisotropicRoughness(max(0.04, roughness), anisoLevel);
  albedoOutput(diffColor);
  diffuseShadingOutput(occlusion * envIrradiance(vectors.normal));
  specularShadingOutput(specOcclusion * pbrComputeSpecularAnisotropic(vectors, specColor, anisotropicRoughness));
}
