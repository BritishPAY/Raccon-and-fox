# Signify DL: две курсовые работы по дисциплине «Глубокое обучение»

* **Работа А: распознавание жестов** (`run_all.py`, `config.json`). Логистическая регрессия против GRU и 1D-CNN, macro-F1.
* **Работа Б: восстановление пропущенных кадров руки** (`run_restore.py`, `config_restore.json`).
  Линейная интерполяция против свёрточного автоэнкодера, MAE в длинах ладони при пропусках 2 и 6 кадров.
  Запуск на Kaggle: `python run_restore.py --data-dir /kaggle/input/competitions/asl-signs --out-dir /kaggle/working/outputs_restore`,
  проверки: `python tests/test_restore.py --out-dir /kaggle/working/outputs_restore`.

Ниже описана работа А; файлы работы Б: `src/restore_data.py`, `src/restore.py`, `tests/test_restore.py`.

**Задача.** Вход: запись одного жеста американского жестового языка (ASL) в виде последовательности ключевых точек
MediaPipe. Выход: один из 25 жестов (`config.json → signs`). Основная метрика: macro-F1 на участниках,
которых не было в обучении.

**Сравнение.** Базовый метод: логистическая регрессия по среднему и стандартному отклонению признаков в окне.
Нейросети: двунаправленная GRU и одномерная CNN. Архитектура и коэффициент регуляризации базовой модели
выбираются только по валидации, после этого обе выбранные модели один раз проверяются на тесте.

**Данные.** Kaggle, соревнование *Google — Isolated Sign Language Recognition* (`asl-signs`). Ключевые точки
уже извлечены MediaPipe Holistic. Видео не используются.

## Состав

| Файл | Что делает |
|---|---|
| `config.json` | Список жестов, длина последовательности, разбиение, параметры моделей и обучения |
| `src/data.py` | parquet → признаки ведущей руки (64 на кадр, 32 кадра), разбиение по участникам, паспорт набора |
| `src/models.py` | Базовая модель, GRU, 1D-CNN (нормализация встроена в сеть) |
| `src/train.py` | Аугментация, обучение с ранней остановкой, выбор по валидации, 3 начальных состояния |
| `src/evaluate.py` | Тест, таблица сравнения, ошибки по классам и участникам, матрица ошибок, рисунки |
| `src/export_onnx.py` | Экспорт выбранной сети в ONNX для Signify и проверка совпадения прогнозов |
| `src/demo.py` | Демонстрация на защите: одна запись → топ-3 жеста |
| `src/make_synthetic.py` | Синтетические данные того же формата, только для проверки запуска |
| `tests/test_pipeline.py` | Проверки из раздела 4.2 методички |
| `run_all.py` | Весь эксперимент одной командой |

## Запуск на Kaggle (рекомендуется: данные не нужно скачивать)

1. Откройте https://www.kaggle.com/competitions/asl-signs и примите правила соревнования (кнопка Join / I Understand and Accept). Без этого данные недоступны.
2. Загрузите папку `dl` как Kaggle Dataset: *Datasets → New Dataset*, архив `signify-dl.zip`, название `signify-dl`.
3. Создайте Notebook. В панели *Input* добавьте соревнование `asl-signs` и датасет `signify-dl`.
4. Выполните в ячейках:

```bash
!cp -r /kaggle/input/signify-dl/dl /kaggle/working/dl
%cd /kaggle/working/dl
!pip install -q onnx onnxruntime
!python run_all.py --data-dir /kaggle/input/asl-signs --out-dir /kaggle/working/outputs
!python tests/test_pipeline.py --out-dir /kaggle/working/outputs
!cd /kaggle/working && zip -qr outputs.zip outputs -x "outputs/dataset.npz"
```

5. Скачайте `/kaggle/working/outputs.zip` (вкладка *Output*). GPU не нужен, расчёт идёт на CPU.

Путь к данным может отличаться, если Kaggle изменит структуру входов. Проверить его можно командой `!ls /kaggle/input`.

## Пробный запуск на своём компьютере (без настоящих данных)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.make_synthetic --out synthetic_islr --participants 16 --reps 3 --spread 0.08
python run_all.py --data-dir synthetic_islr --out-dir outputs_synth --epochs 3
python tests/test_pipeline.py --out-dir outputs_synth
```

Займёт несколько минут. Цифры синтетического запуска в работу **не переносятся**: он только проверяет,
что программа работает.

## Что получится в `outputs/`

| Файл | Для какого раздела записки |
|---|---|
| `dataset_passport.json`, `split.csv` | 2.1: паспорт набора, журнал разбиения (train/val/test/excluded и причина) |
| `baseline_val.csv`, `nets_val.csv`, `selection.json`, `runs/*/log.csv` | 2.2: подбор по валидации, журнал обучения |
| `results_table.md`, `results_table.csv`, `results.json` | 3: таблица сравнения (как таблица 3 методички) |
| `per_class.csv`, `confusion_matrix.csv`, `confused_pairs.csv`, `errors.csv`, `per_participant.csv` | 3: разбор ошибок |
| `figures/learning_curves.png`, `figures/confusion_matrix.png`, `figures/confused_pair.png` | Рисунки |
| `signify_model.onnx`, `signify_model.json` | Модель и описание предобработки для встраивания в Signify |
| `environment.json` | Версии библиотек и конфигурация запуска |

## Демонстрация

```bash
python -m src.demo --data-dir /kaggle/input/asl-signs --out-dir /kaggle/working/outputs \
  --record train_landmark_files/<participant_id>/<sequence_id>.parquet
```

Для показа берите запись из тестовой части: участники перечислены в `dataset_passport.json`, записи в `split.csv`.

## Модели на сайте Signify

Обе обученные модели работают прямо на сайте, на странице **🧠 Neural nets**
(`https://britishpay.github.io/Raccon-and-fox/#/ai`), в браузере, без сервера:

* **N.1** — родитель показывает жест перед веб-камерой, 1D-CNN (`results/A/signify_model.onnx`) называет его
  и показывает уверенность для других вариантов;
* **N.2** — записываются 16 кадров руки, середина стирается, и на графике видно, как её дорисовывают прямая
  линия и автоэнкодер (`results/B/signify_restore.onnx`), с ошибкой каждого способа;
* ниже — итоговые цифры на тесте (читаются из `results/*/results.json`), графики и ссылки на код.

Подготовка данных в браузере (`js/dl.js`) повторяет `src/data.py` и `src/restore.py`. Совпадение проверяется:

```bash
python -m tests.make_web_fixture --data <папка с данными ISLR>   # эталон Python → tests/dl_fixture.json
node ../tests/dl.test.mjs     # признаки и входы автоэнкодера в JS = Python; с onnxruntime-web — и выходы моделей
python3 ../tests/e2e_ai.py    # страница в браузере: ответы моделей = Python, обе демонстрации работают
```

Обучающие видео сняты вертикально (3:4), веб-камера — горизонтально (4:3), а MediaPipe считает x в долях
ширины кадра, y — в долях высоты. Поэтому страница пересчитывает координаты веб-камеры в пропорции обучающих
видео (`js/dl.js → toDatasetFrame`). Пропорции проверены на данных: по длинам костей руки отношение высоты
кадра к ширине получилось 1,28–1,31 (ожидалось 1,33). Скрипт — `tests/export_web_samples.py`; он же выгружает
`results/A/test_samples.json`: 43 записи тестовых участников, которые страница распознаёт в режиме
«запись участника» и «распознать все записи».

Ограничение: модель N.1 обучена на видео со смартфонов, а на сайте — веб-камера, поэтому вживую она может
ошибаться чаще, чем на тесте.

## Готовые компоненты и собственная работа

* **Готовые:** MediaPipe Holistic (извлечение точек выполнено организаторами набора, сеть не дообучалась),
  PyTorch, scikit-learn.
* **Собственные:** выбор жестов, признаки и их нормализация, разбиение по участникам, базовая модель,
  архитектуры GRU и CNN, аугментация, обучение и выбор по валидации, анализ ошибок, экспорт в браузер.

## Результаты итоговых расчётов (папка `results/`)

* `results/A/` — работа А (Kaggle, notebook13cb33711d, версия 1): таблицы, рисунки, журналы обучения, веса
  (`runs/cnn_s42/model.pt` — выбранная 1D-CNN), `signify_model.onnx` и `signify_model.json` для браузера.
* `results/B/` — работа Б (Kaggle, notebook34cacd95a4, версия 1): таблицы, рисунки, журналы обучения, веса
  (`runs/ae_b64_s42/model.pt` — выбранный автоэнкодер), `signify_restore.onnx`.

Файлы `dataset.npz` и `windows.npz` (подготовленные признаки) не включены: они пересоздаются командой запуска.
Само приложение Signify (index.html, js/, css/, tests/) в рамках курсовых работ не изменялось.
