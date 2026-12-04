## Мультишейдерный рендеринг и подключение сторонних шейдеров (на примере звёздного неба)

### 1. Как использовать несколько шейдеров в одной сцене Kivy
В Kivy одна инструкция `RenderContext` хранит **одну** скомпилированную шейдерную программу (`vs` + `fs`). Поэтому, если в сцене нужны разные визуальные эффекты (например, процедурный космос на фоне, статические астероиды и корабли со скиннингом/двигателями), используется простое правило: **один `RenderContext` на каждый уникальный шейдер**.

Вложенные `RenderContext` добавляются в корневой `canvas` виджета как обычные графические инструкции:
1. **Слой 1 (`sky_canvas` со шейдером `starfield`)**: рисует полноэкранный прямоугольник (`Rectangle`) или сферу неба в самом начале кадра (с выключенным `GL_DEPTH_TEST` или записью глубины, чтобы фон всегда оставался позади).
2. **Слой 2 (`world_canvas` со шейдером `lit3d`)**: рисует 3D-объекты сцены поверх фона.
3. **Слой 3 (`skinned_canvas` со шейдером `skinned3d`)**: рисует анимированных персонажей.

Передавать общие переменные (например, `u_time` для анимации звёзд или `projection_mat`) можно прямо в нужный контекст:
```python
self.sky_canvas['u_time'] = self.total_time
self.sky_canvas['u_resolution'] = (float(self.width), float(self.height))
```

---

### 2. Как адаптировать чужой шейдер (Shadertoy / GitHub) под движок `Igrodelika`
Большинство бесплатных фрагментных шейдеров в сети написаны в стиле **Shadertoy**, где используются свои имена стандартных переменных. Чтобы такой шейдер заработал в Kivy (`OpenGL ES 2.0` / `GLSL 1.20`), достаточно сделать 3 механические правки:

| Что в Shadertoy / GitHub | На что меняем в Kivy (`Igrodelika`) |
| :--- | :--- |
| `void mainImage(out vec4 fragColor, in vec2 fragCoord)` | `void main(void)` и запись результата в `gl_FragColor = ...;` |
| `iTime` | `uniform float u_time;` (передаём накопленное время из `update(dt)`) |
| `iResolution` | `uniform vec2 u_resolution;` (или используем нормализованные UV `tex_coord0` от `0.0` до `1.0`) |
| `fragCoord / iResolution.xy` | Готовый `varying vec2 tex_coord0;` из вершинного шейдера |
| `iChannel0` (текстура шума) | `uniform sampler2D texture0;` (передаётся автоматически, если у `Mesh`/`Rectangle` задан `texture=...`) |

### Пример готового шейдера звёздного неба для стрелялки (`assets/shaders/starfield.frag`)
Вершинный шейдер берём стандартный (`lit3d.vert` или 2D-вариант с `vPosition` и `vTexCoords0`), а во фрагментном пишем процедурную генерацию нескольких слоёв движущихся звёзд вообще без текстур:

```glsl
#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;

uniform float u_time;
uniform vec2 u_resolution;

// Быстрый псевдослучайный хэш для координат ячейки
float hash21(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main(void) {
    // Корректируем пропорции экрана, чтобы звёзды оставались круглыми
    vec2 uv = tex_coord0 - 0.5;
    uv.x *= u_resolution.x / max(u_resolution.y, 1.0);

    vec3 col = vec3(0.02, 0.02, 0.05); // Глубокий тёмно-синий фон космоса

    // 3 слоя звёзд с разной скоростью и яркостью (эффект параллакса)
    for (float i = 0.0; i < 3.0; i += 1.0) {
        float depth = fract(i * 0.33);
        float scale = mix(18.0, 6.0, depth);
        vec2 layer_uv = uv * scale + vec2(0.0, u_time * (0.15 + depth * 0.35));

        vec2 gv = fract(layer_uv) - 0.5;
        vec2 id = floor(layer_uv);

        float rnd = hash21(id + i * 17.0);
        if (rnd > 0.85) {
            vec2 offset = vec2(fract(rnd * 31.7) - 0.5, fract(rnd * 73.1) - 0.5) * 0.6;
            float d = length(gv - offset);
            float star = smoothstep(0.08, 0.0, d) * (0.4 + 0.6 * depth);
            col += vec3(0.8, 0.9, 1.0) * star;
        }
    }

    gl_FragColor = vec4(col, 1.0);
}
```
