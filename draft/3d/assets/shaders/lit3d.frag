#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
varying vec3 v_normal;

uniform vec4 color;
uniform sampler2D texture0;

void main(void) {
    vec4 tex_color = texture2D(texture0, tex_coord0);
    float alpha = tex_color.a * color.a;
    if (alpha < 0.78) discard;

    vec3 light_dir = normalize(vec3(0.4, 0.8, 0.5));
    float diff = 0.65 + 0.35 * abs(dot(normalize(v_normal), light_dir));
    gl_FragColor = vec4(tex_color.rgb * color.rgb * diff, alpha);
}
