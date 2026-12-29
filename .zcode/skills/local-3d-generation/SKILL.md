---
name: local-3d-generation
description: Локальная генерация сетки по изображению через Hunyuan3D 2.1. Используй для входа RGBA, seed, octree, контроля памяти генератора и превью его результатов.
---

# Hunyuan3D 2.1

Внешняя установка и все пути ниже относятся к `C:\AI\HY3D2`. Для активного портрета 1860-х начинай с Harness в репозитории. Запускай генератор только по задаче на новую сетку. [Пригодность результатов, проекция текстуры и прежние варианты](references/previous-runs.md).

Выбор генератора зафиксирован 15 октября 2026 года. Перед распространением результатов учитывай территориальные условия из `Hunyuan3D2_WinPortable\Hunyuan3D-2.1\LICENSE` (`Territory`, п. 5c). Предыдущий выбор инструмента сам по себе не разрешает публикацию.

## 1. Вход
Картинка RGBA с прозрачным фоном, объект по центру квадрата. **Альфу бинаризовать** (порог 128): с мягкой альфой голова генерируется пустым кубом.
```python
from PIL import Image
im = Image.open(SRC).convert('RGBA')
a = im.getchannel('A').point(lambda v: 255 if v >= 128 else 0); im.putalpha(a)
im = im.crop(a.getbbox()); w, h = im.size; s = max(w, h)
c = Image.new('RGBA', (s, s), (0, 0, 0, 0)); c.paste(im, ((s - w) // 2, (s - h) // 2)); c.save(OUT)
```
Готовить проектным `.venv\Scripts\python.exe` (Pillow есть). Входы кладутся в `C:\AI\HY3D2\in\` (`head_hard.png`, `bust_hard.png`, `full_hard.png`) — новый вход под новым именем, старые не перезаписывать.
Голову брать кропом из `art/source/alexander_ii_short.png` (лицо крупнее, чем в полный рост): макушка с волосами, бакенбарды, шея и верх воротника, поле ~8% по краям — как в удачном `in\head_hard.png` (1024×1024, превью `in\head_hard_preview.jpg`). Координаты кропа подобрать, посмотреть превью на сером фоне самому и показать пользователю до запуска.

## 2. Один seed на процесс

В прошлых запусках потребовалось около 52 ГБ commit. Предупреди о нагрузке и проверь запас commit, RAM и VRAM. При нехватке отложи запуск. Не совмещай его с тяжёлыми процессами Blender. WMI отделяет процесс от консоли, но не ограничивает память. Лимиты Harness здесь не действуют.

Перед каждым вариантом проверь свободную память в PowerShell. Если измерения недоступны, проверь диспетчер задач.

```powershell
$m = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory -ErrorAction Stop
"Free RAM MiB = $($m.AvailableMBytes), free commit GiB = $(($m.CommitLimit - $m.CommittedBytes) / 1GB)"
nvidia-smi --query-gpu=memory.free --format=csv
```

Выбери подготовленный вход (`bust_hard.png` для бюста, `head_hard.png` для головы) и одно значение `$seed`. Для каждого запуска используй новый каталог и лог.

```powershell
[int]$seed = 7
$inputFile = 'C:\AI\HY3D2\in\head_hard.png'
if (!(Test-Path -LiteralPath $inputFile -PathType Leaf)) { throw "Missing $inputFile" }
$out = "C:\AI\HY3D2\out\run_$([guid]::NewGuid().ToString('N'))"
$cmd = "cmd.exe /c C:\AI\HY3D2\run_gen.bat $inputFile $out --octree 512 --seeds $seed > $out.log 2>&1"
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd; CurrentDirectory = 'C:\AI\HY3D2' }
if ($r.ReturnValue -ne 0) { throw "WMI error $($r.ReturnValue)" }
"pid=$($r.ProcessId) log=$out.log"
```

Параметры `hy3d_gen.py`: `--seeds N`, `--octree 512` (**по умолчанию в скрипте 256** — грубее; всегда указывать 512 явно), `--steps 50`, `--guidance 5.0`, `--faces 40000` (после упрощения), `--no-tex` (только форма). `run_gen.bat` уже ставит `PYTHONIOENCODING=utf-8` — без него падало на китайском выводе (`UnicodeEncodeError: 'charmap'`).

## 3. Контроль и превью

- Смотри `Select-String -LiteralPath "$out.log" -Pattern 'DONE|Error'` и данные `tools\memlog.ps1`. На старых прогонах форма занимала около четырёх минут, текстура ещё минуту. При сбое проверь PID и командную строку именно своего процесса. Не останавливай чужие процессы по общему совпадению имени.
- Перед следующим seed или Blender дождись `ALL DONE` и завершения процесса. При отсутствии маркера разбери лог. Предупреждения Triton и `CLEANUP SKIPPED` встречались и при завершённых прогонах. Проверь выходные файлы и сетку.
- Выход `out\<имя>\seed<N>\`: `white_mesh_full.glb` (сырая форма, ~2 млн треугольников), `white_mesh.obj` (40k), при генерации текстуры `textured_mesh.obj/.glb` + `textured_mesh.jpg` (albedo), `_metallic.jpg`, `_roughness.jpg`, `stats.json`; в `out\<имя>\input_rgba.png` — что реально ушло в сеть.

Для превью формы после генерации используй отдельный процесс из PowerShell. Проверь все четыре вида и сравни варианты.

```powershell
$prefix = "C:\AI\HY3D2\render\$(Split-Path -Leaf $out)_s$seed"
& 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe' -b --factory-startup --python-exit-code 1 --python C:\AI\HY3D2\tools\preview_obj.py -- "$out\seed$seed\white_mesh.obj" $prefix
```
