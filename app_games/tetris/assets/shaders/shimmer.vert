#ifdef GL_ES
    precision highp float;
#endif

attribute vec2 vPosition;
attribute vec2 vTexCoords0;
attribute vec4 vColor;

uniform mat4 modelview_mat;
uniform mat4 projection_mat;

varying vec2 tex_coord0;
varying vec2 v_world_pos;
varying vec4 v_color;

void main(void) {
    tex_coord0 = vTexCoords0;
    v_world_pos = vPosition;
    v_color = vColor;
    gl_Position = projection_mat * modelview_mat * vec4(vPosition, 0.0, 1.0);
}
