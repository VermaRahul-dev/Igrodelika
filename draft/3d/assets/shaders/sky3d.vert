#ifdef GL_ES
    precision highp float;
#endif

attribute vec3 vPosition;
attribute vec3 vNormal;
attribute vec2 vTexCoords0;

uniform mat4 modelview_mat;
uniform mat4 projection_mat;

varying vec2 tex_coord0;
varying vec3 v_normal;

void main(void) {
    tex_coord0 = vTexCoords0;
    v_normal = vNormal;
    gl_Position = projection_mat * modelview_mat * vec4(vPosition, 1.0);
}