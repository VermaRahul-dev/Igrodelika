#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;
uniform vec4 u_bg_color;

float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash21(i);
    float b = hash21(i + vec2(1.0, 0.0));
    float c = hash21(i + vec2(0.0, 1.0));
    float d = hash21(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// Слой поднимающихся тлеющих искр
vec3 renderEmbers(vec2 uv, float aspect, float t, float scale, float speed, float seed) {
    vec2 p = vec2(uv.x * aspect, uv.y) * scale;
    p.y -= t * speed;
    // Лёгкое покачивание искр воздушным потоком
    p.x += sin(p.y * 1.4 + t * 1.5 + seed) * 0.25;

    vec2 id = floor(p);
    vec2 f = fract(p) - 0.5;

    float rnd = hash21(id + seed);
    if (rnd < 0.72) return vec3(0.0);

    vec2 offset = vec2(hash21(id + 13.7), hash21(id + 29.1)) - 0.5;
    float d = length(f - offset * 0.55);

    float pulse = 0.55 + 0.45 * sin(t * (3.0 + rnd * 4.0) + rnd * 25.0);
    float core = smoothstep(0.11, 0.01, d) * pulse;
    float glow = smoothstep(0.32, 0.02, d) * pulse * 0.45;

    vec3 emberCol = mix(vec3(1.0, 0.35, 0.08), vec3(1.0, 0.85, 0.32), rnd);
    return emberCol * (core + glow);
}

void main(void) {
    vec2 uv = gl_FragCoord.xy / max(u_resolution, vec2(1.0));
    float aspect = u_resolution.x / max(u_resolution.y, 1.0);

    float bgLum = dot(u_bg_color.rgb, vec3(0.299, 0.587, 0.114));
    bool isLight = bgLum > 0.45;

    // 1. Фоновая каменная кладка с рельефом
    vec2 stoneUV = vec2(uv.x * aspect, uv.y) * 9.0;
    float row = floor(stoneUV.y);
    stoneUV.x += mod(row, 2.0) * 0.5;
    vec2 cell = fract(stoneUV);
    vec2 cellId = floor(stoneUV);

    float mortar = smoothstep(0.0, 0.06, cell.x) * smoothstep(1.0, 0.94, cell.x)
                 * smoothstep(0.0, 0.08, cell.y) * smoothstep(1.0, 0.92, cell.y);
    float grain = noise(stoneUV * 4.5) * 0.12 + hash21(cellId) * 0.08;

    vec3 baseStone = isLight
        ? mix(vec3(0.76, 0.79, 0.75), vec3(0.86, 0.89, 0.84), mortar) + (grain - 0.08) * 0.5
        : mix(vec3(0.03, 0.035, 0.045), vec3(0.075, 0.085, 0.105), mortar) + grain * 0.35;

    // 2. Тёплое мерцание факелов по левому и правому краям экрана
    float flickerL = 0.85 + 0.15 * sin(u_time * 5.3) * cos(u_time * 3.1);
    float flickerR = 0.85 + 0.15 * sin(u_time * 4.7 + 2.0) * cos(u_time * 3.8);

    float torchL = exp(-length((uv - vec2(0.06, 0.52)) * vec2(aspect, 1.0)) * 2.4) * flickerL;
    float torchR = exp(-length((uv - vec2(0.94, 0.52)) * vec2(aspect, 1.0)) * 2.4) * flickerR;

    vec3 torchLight = isLight
        ? vec3(1.0, 0.78, 0.42) * (torchL + torchR) * 0.16
        : vec3(1.0, 0.42, 0.12) * (torchL + torchR) * 0.32;

    // 3. Восходящие искры (3 слоя глубины)
    vec3 embers = vec3(0.0);
    embers += renderEmbers(uv, aspect, u_time, 7.0, 0.32, 1.1);
    embers += renderEmbers(uv, aspect, u_time, 12.0, 0.48, 4.7) * 0.75;
    embers += renderEmbers(uv, aspect, u_time, 18.0, 0.65, 9.3) * 0.45;

    if (isLight) {
        embers *= 0.45;
    }

    // 4. Мягкая виньетка к углам
    float vig = 1.0 - smoothstep(0.45, 1.25, length((uv - 0.5) * vec2(1.15, 1.0)));
    vec3 col = (baseStone + torchLight) * mix(0.65, 1.0, vig) + embers;

    gl_FragColor = vec4(col, 1.0);
}
