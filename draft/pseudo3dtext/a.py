import sys
from pathlib import Path
from ui_kit import UIAssetManager

print('argv[0] =', sys.argv[0])
print('cwd     =', Path.cwd())
print('app_dir =', Path(sys.argv[0]).resolve().parent)
print('theme_paths:')
for p in UIAssetManager.shared.theme_paths:
    print('  ', p, 'exists=', p.is_dir(),
          'files=', [f.name for f in p.glob('*.json')] if p.is_dir() else [])