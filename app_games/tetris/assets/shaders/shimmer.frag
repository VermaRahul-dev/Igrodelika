#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
varying vec2 v_world_pos;

uniform float u_time;
uniform vec4 color;
uniform sampler2D texture0;   // ← Kivy автоматически привязывает текстуру Mesh

void main(void) {
    vec4 tex = texture2D(texture0, tex_coord0);
    vec4 base = tex * color;              // цвет тайла = текстура * тинт
    if (base.a <= 0.01) discard;

    float cycle = fract(u_time * 0.34);
    float sweep = mix(-220.0, 920.0, cycle);
    float diag = v_world_pos.x * 0.7 + v_world_pos.y * 0.7;
    float dist = abs(diag - sweep);
    float glint_wide = smoothstep(75.0, 0.0, dist);
    float glint_core = smoothstep(18.0, 0.0, dist);

    vec3 lit = mix(base.rgb, vec3(1.0), glint_wide * 0.38 + glint_core * 0.45);
    gl_FragColor = vec4(lit, base.a);
}