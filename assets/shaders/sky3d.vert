// todo use assets\shaders\lit3d.vert
#ifdef GL_ES
    precision highp float;
#endif

attribute vec3 vPosition;
attribute vec3 vNormal;
attribute vec2 vTexCoords0;

uniform mat4 modelview_mat;
uniform mat4 projection_mat;
uniform mat4 u_model_mat;

varying vec2 tex_coord0;
varying vec3 v_normal;
varying vec3 v_world_pos;

void main(void) {
    tex_coord0 = vTexCoords0;
    vec4 world_pos = u_model_mat * vec4(vPosition, 1.0);
    v_world_pos = world_pos.xyz;
    v_normal = mat3(u_model_mat) * vNormal;
    gl_Position = projection_mat * modelview_mat * vec4(vPosition, 1.0);
}
