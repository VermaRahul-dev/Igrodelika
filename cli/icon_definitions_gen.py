import re

with open('materialdesignicons.css', 'r', encoding='utf-8') as f:
    css = f.read()

# Находим все пары .mdi-<имя>::before { content: "\F024B"; }
matches = re.findall(r'\.mdi-([a-z0-9-]+)::before\s*\{\s*content:\s*"\\([0-9A-Fa-f]+)";', css)

with open('mdi_icons.py', 'w', encoding='utf-8') as out:
    out.write('# Auto-generated from official MaterialDesign-Webfont CSS\n')
    out.write('MDI_ICONS = {\n')
    for name, hex_code in matches:
        # Дополняем hex-код до 8 символов для формата \U000F024B
        out.write(f"    '{name}': '\\U{int(hex_code, 16):08X}',\n")
    out.write('}\n')

print(f'Сгенерировано иконок: {len(matches)}')