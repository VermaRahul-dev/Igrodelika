#ifdef GL_ES
    precision highp float;
#endif

attribute vec3 vPosition;
attribute vec3 vNormal;
attribute vec2 vTexCoords0;
attribute vec4 vJoints;
attribute vec4 vWeights;

uniform mat4 modelview_mat;
uniform mat4 projection_mat;
uniform mat4 u_bones[64];

varying vec2 tex_coord0;
varying vec3 v_normal;

void main(void) {
    mat4 skin_mat =
        vWeights.x * u_bones[int(vJoints.x)] +
        vWeights.y * u_bones[int(vJoints.y)] +
        vWeights.z * u_bones[int(vJoints.z)] +
        vWeights.w * u_bones[int(vJoints.w)];

    vec4 skinned_pos = skin_mat * vec4(vPosition, 1.0);
    vec3 skinned_norm = mat3(skin_mat) * vNormal;

    tex_coord0 = vTexCoords0;
    v_normal = skinned_norm;
    gl_Position = projection_mat * modelview_mat * skinned_pos;
}
