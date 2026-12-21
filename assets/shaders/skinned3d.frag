#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
varying vec3 v_normal;
varying vec3 v_world_pos;

uniform vec4 color;
uniform sampler2D texture0;

uniform vec3 u_sun_dir;
uniform vec4 u_sun_color;
uniform float u_ambient;

uniform int u_light_count;
uniform vec3 u_light_pos[8];
uniform vec4 u_light_color[8];
uniform float u_light_radius[8];

void main(void) {
    vec4 tex_color = texture2D(texture0, tex_coord0);
    float alpha = tex_color.a * color.a;
    if (alpha < 0.35) discard;

    vec3 norm = normalize(v_normal);

    bool has_sun = length(u_sun_dir) > 0.001;
    vec3 sun_d = has_sun ? normalize(u_sun_dir) : normalize(vec3(0.4, 0.8, 0.5));
    vec3 sun_c = has_sun ? u_sun_color.rgb : vec3(1.0, 1.0, 1.0);
    float amb = has_sun ? u_ambient : 0.65;

    float sun_ndotl = max(dot(norm, sun_d), 0.0);
    float sun_vis = has_sun ? smoothstep(-0.15, 0.25, sun_d.y) : 1.0;
    vec3 total_light = vec3(amb) + sun_c * (0.35 * sun_ndotl * sun_vis);

    for (int i = 0; i < 8; i++) {
        if (i >= u_light_count) break;
        vec3 to_light = u_light_pos[i] - v_world_pos;
        float dist = length(to_light);
        float rad = max(u_light_radius[i], 0.001);
        if (dist < rad) {
            float att = clamp(1.0 - dist / rad, 0.0, 1.0);
            att = att * att;
            float ndotl = 0.35 + 0.65 * max(dot(norm, to_light / max(dist, 0.0001)), 0.0);
            total_light += u_light_color[i].rgb * u_light_color[i].a * (att * ndotl);
        }
    }

    gl_FragColor = vec4(tex_color.rgb * color.rgb * total_light, alpha);
}
