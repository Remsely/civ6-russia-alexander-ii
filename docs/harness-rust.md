# Rust для диагностики портрета · 28 декабря 2026

Обновление. Все три проекта собраны и проверены в [эксперименте прямого моделирования](harness-direct-rust.md). Sculta доступна в команде `part`. Ниже сохранена история предыдущего отбора.

Для сравнения сохранённых сеток внедрена собственная [утилита delta](harness-rust-lab.md). Ниже описана проверка внешних библиотек.

Оставили расчёт поз в Blender. Для `scan` нужны координаты вершин после вычисления рига и модификаторов исходной сцены на каждом кадре. Ни у одного кандидата не нашли подтверждения эквивалентного чтения этой сцены. Передача уже вычисленных сеток другому процессу сохраняет расходы Blender и добавляет обмен данными. Ускорение и экономия памяти не установлены. Сборку, установку и запуск этих инструментов не выполняли, ассеты им не передавали.

## Проверенные исходники

Ссылки закреплены за коммитами репозиториев `wrong-nebula`. Статус подписи взят из GitHub API `commit.verification.reason`. Число пакетов относится ко всему `Cargo.lock`, включая необязательные зависимости.

| Проект и ревизия | Лицензия workspace | Подпись | Внешние пакеты | Вывод |
|---|---|---|---:|---|
| [Sculta 6b63c23](https://github.com/wrong-nebula/sculta/tree/6b63c235f32a2a57ebeb0b914f04cd6b4e669208) | GPL-3.0-or-later | unsigned | [17](https://github.com/wrong-nebula/sculta/blob/6b63c235f32a2a57ebeb0b914f04cd6b4e669208/Cargo.lock) | Моделирование B-rep. [build.rs](https://github.com/wrong-nebula/sculta/blob/6b63c235f32a2a57ebeb0b914f04cd6b4e669208/crates/sculta-core/build.rs) при включённом JPEG компилирует встроенный C и ассемблер на поддерживаемых Linux и macOS, под Windows пропускает этот шаг. |
| [Hullyeah 8f1f97c](https://github.com/wrong-nebula/hullyeah/tree/8f1f97c746dcc5f4b2a5a5c859e2705a7d86d4ec) | MIT OR Apache-2.0 | valid | [0](https://github.com/wrong-nebula/hullyeah/blob/8f1f97c746dcc5f4b2a5a5c859e2705a7d86d4ec/Cargo.lock) | Обработка статических сеток, упрощение, UV и коллизии. В дереве нет build.rs. Упрощение меняет соответствие вершин между кадрами. |
| [BoneDry d9e3474](https://github.com/wrong-nebula/bonedry/tree/d9e347466d24891163e0ead9c23fe6a5d262b4a3) | MIT OR Apache-2.0 | valid | [13](https://github.com/wrong-nebula/bonedry/blob/d9e347466d24891163e0ead9c23fe6a5d262b4a3/Cargo.lock) | Собственная кинематика и анимация. В дереве нет build.rs. Версия serde_json 1.0.154 попадает в диапазоны трёх предупреждений RustSec. |

## Границы проверки

Для всех 20 уникальных пар «пакет, версия» из двух непустых наборов вычислили SHA-256 архивов `.crate` с [static.crates.io](https://static.crates.io) в памяти. Все совпали с checksum соответствующих lock-файлов. В манифестах зависимостей сборочные скрипты объявлены у proc-macro2, quote, serde, serde_core, serde_json, thiserror и zmij. Процедурные макросы есть у serde_derive и thiserror-impl. Содержимое всего исполняемого при сборке кода не аудировано.

Сопоставили имена пакетов с каталогом [RustSec 9cf119a](https://github.com/RustSec/advisory-db/tree/9cf119a0fb78a6366f6b65fe71e6a8bdee3d52e8/crates) и вручную проверили диапазоны девяти записей для serde_json, shlex и smallvec. Для версий из Sculta совпадений не нашли. Для BoneDry применимы [RUSTSEC-2026-0649](https://rustsec.org/advisories/RUSTSEC-2026-0649.html), [0650](https://rustsec.org/advisories/RUSTSEC-2026-0650.html) и [0659](https://rustsec.org/advisories/RUSTSEC-2026-0659.html). Все три исправления есть с serde_json 1.0.157. Достижимость затронутых путей через CLI BoneDry не проверяли.

Эта сверка не подтверждает безопасность бинарников. Повод вернуться к испытаниям появится при измеримом узком месте в обработке уже полученной геометрии. Для сравнения нужны изолированный запуск на одноразовых данных, совпадение диагностики и замер полного времени с передачей данных и пиком памяти процессов.
