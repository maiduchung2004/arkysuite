# Auto Arena assets

The Arena Flag (`flag.png`) is the original transparent 84 x 84 px [`token_pvpkey.png`](https://github.com/CeciliaBot/E7Assets-Temp/blob/4c1a75607b29046f4aed3bf9b5722b9782fb138c/assets/item/token_pvpkey.png) from CeciliaBot/E7Assets-Temp.

Regenerate the six desktop sizes from `secret-shop/` with its Python environment.

```powershell
.venv/Scripts/python.exe -c "import build_assets as b, os; a=os.path.abspath('../auto-arena/assets'); b.build_ui_icons({'flag':os.path.join(a,'flag.png')},a)"
```
