#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
varying vec3 v_normal;

uniform vec4 color;
uniform vec4 u_horizon_color;
uniform vec3 u_sun_dir;
uniform vec4 u_sun_color;

void main(void) {
    float h = clamp(tex_coord0.y, 0.0, 1.0);
    float factor = pow(h, 0.65);
    vec3 sky = mix(u_horizon_color.rgb, color.rgb, factor);

    vec3 view_dir = normalize(-v_normal);
    float sun_dot = max(dot(view_dir, normalize(u_sun_dir)), 0.0);
    float halo = pow(sun_dot, 12.0) * 0.35;
    float disc = smoothstep(0.996, 0.999, sun_dot) * 1.4;

    sky += u_sun_color.rgb * (halo + disc);
    gl_FragColor = vec4(sky, 1.0);
}
