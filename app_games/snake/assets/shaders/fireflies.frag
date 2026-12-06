#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

void main(void) {
    vec2 uv = tex_coord0 - 0.5;
    uv.x *= u_resolution.x / max(u_resolution.y, 1.0);
    
    vec3 col = vec3(0.03, 0.05, 0.06);
    
    for (float i = 0.0; i < 18.0; i += 1.0) {
        float h = hash(vec2(i, i * 1.3));
        float speed = 0.08 + h * 0.14;
        vec2 pos = vec2(
            sin(u_time * speed + h * 6.28) * 0.65,
            fract(h + u_time * speed * 0.4) * 1.2 - 0.6
        );
        float size = 0.012 + h * 0.02;
        float glow = size / max(length(uv - pos), 0.001);
        col += vec3(0.04, 0.26, 0.22) * pow(glow, 1.8) * 0.35;
    }
    
    gl_FragColor = vec4(col, 1.0);
}
