# Локальный запуск Kev 1.0

Курсор использует [Kev](https://github.com/jaredpalmer/kev/tree/kev-1.0) как планировщик. На вход подаётся текст запроса после удаления распознанных email и номера заказа. Модель выбирает одно из шести намерений. Распределение по классам видно в «Шагах агента». Уверенность Kev показывает, насколько максимум распределения выше равномерной вероятности. Например, для шести классов максимум 80% даёт уверенность 76% по [формуле Kev](https://github.com/jaredpalmer/kev/blob/kev-1.0/kev/api.py). Это не оценка доли правильных ответов.

![Выбор планировщика в веб-чате](docs/screenshots/models.jpg)

## Подготовка

Для отдельного сервера модели нужны Git, uv, Python 3.12 и доступ к базовым весам. На Apple Silicon сервис поддерживает MLX. Скрипт клонирует исходники с тегом kev-1.0, создаёт окружение в .kev/src и использует версию адаптера v1.0. Каталог .kev исключён из Git. В публичный репозиторий веса не входят.

| Планировщик | Базовая модель и ревизия | Порт |
| --- | --- | ---: |
| kev-0.8b | [Qwen3.5-0.8B-Base](https://huggingface.co/Qwen/Qwen3.5-0.8B-Base/tree/dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68) | 8009 |
| kev-4b | [Qwen3.5-4B-Base](https://huggingface.co/Qwen/Qwen3.5-4B-Base/tree/1001bb4d826a52d1f399e183466143f4da7b741b) | 8010 |

Для первого запуска нужны и адаптер, и соответствующая базовая модель. Скрипт также поддерживает локально распакованные [релизные адаптеры](https://github.com/jaredpalmer/kev/releases/tag/kev-1.0) в .kev/weights/kev-0.8b и .kev/weights/kev-4b. Если базовые модели уже есть в кеше Hugging Face с нужными ревизиями и среда установлена, можно задать HF_HUB_OFFLINE=1.

## Если Hugging Face недоступен

В экспериментах использовались сторонние копии [0.8B на Kaggle](https://www.kaggle.com/models/akzsh5100/qwen3-5-0-8b-base/PyTorch/transformers) и [4B на Kaggle](https://www.kaggle.com/models/paragkale/qwenqwen3-5-4b-base/Transformers/default). Весь код выполняется локально. Модели получают только текст после извлечения номера заказа и email. Сеть нужна для установки зависимостей и получения артефактов.

Выполните из корня проекта в Bash или Zsh. Для загрузки релиза используется GitHub CLI. Веса и архивы занимают около 20 ГБ, если хранить оба размера.

```sh
mkdir -p .kev/weights
(
  set -e
  cd .kev/weights
  gh release download kev-1.0 -R jaredpalmer/kev -p 'kev-0.8b.tar.gz' -p 'kev-4b.tar.gz' -p SHA256SUMS.txt --skip-existing
  grep -E 'kev-(0[.]8|4)b[.]tar[.]gz$' SHA256SUMS.txt | shasum -a 256 -c -
  tar xzf kev-0.8b.tar.gz
  tar xzf kev-4b.tar.gz
)
curl -fL --retry 5 -C - -o .kev/small.tgz https://www.kaggle.com/api/v1/models/akzsh5100/qwen3-5-0-8b-base/PyTorch/transformers/1/download
python3 prepare_kev.py kev-0.8b .kev/small.tgz
curl -fL --retry 5 -C - -o .kev/large.tgz https://www.kaggle.com/api/v1/models/paragkale/qwenqwen3-5-4b-base/Transformers/default/1/download
python3 prepare_kev.py kev-4b .kev/large.tgz
```

[Подготовка базы](prepare_kev.py) извлекает только конфигурацию, индекс и файлы safetensors. Для каждого файла весов проверяется SHA-256 по карточкам Qwen — [0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B-Base/blob/main/model.safetensors-00001-of-00001.safetensors), [4B, часть 1](https://huggingface.co/Qwen/Qwen3.5-4B-Base/blob/main/model.safetensors-00001-of-00002.safetensors), [4B, часть 2](https://huggingface.co/Qwen/Qwen3.5-4B-Base/blob/main/model.safetensors-00002-of-00002.safetensors). Токенизатор берётся из релиза Kev. Контрольные суммы относятся к тензорам, а не ко всему архиву.

После проверки файлы попадают в отдельный кеш .kev/hub. При повторном запуске достаточно выполнить run-kev.sh. [Офлайн-загрузчик](offline_kev.py) направляет запрос Kev за списком файлов нужной ревизии в этот кеш. Он не меняет веса или метод вычисления вероятностей.

## Запуск и проверка

Запускайте размеры последовательно, особенно при 16 ГБ общей памяти. В первом терминале из корня проекта запустите выбранный сервер и дождитесь сообщения о готовности. В сравнительном эксперименте использовался режим COURSE_KEV_BITS=4. Он требует Apple Silicon и MLX. После слияния LoRA линейные слои и таблица эмбеддингов квантуются в памяти (affine, 4 бита, группы по 64). Исходные файлы и голова классификатора сохраняют исходную точность. Запуск всё равно требует памяти для загрузки полной базы. Без этой переменной на тестовом Mac использовался BF16.

```sh
COURSE_KEV_BITS=4 ./run-kev.sh kev-0.8b
```

Во втором терминале проверьте ответы модели, прогоните диалоги и запустите чат.

```sh
python3 benchmark.py kev-0.8b
python3 evaluate.py --backend kev-0.8b
python3 server.py --backend apple
```

Для варианта Apple нужен скомпилированный [адаптер](README.md#веб-чат). Без Apple выполните `python3 server.py`. Откройте [чат](http://127.0.0.1:8765), нажмите название модели и выберите Kev 0.8B. Для второго размера остановите первый сервер через Ctrl+C и выполните `COURSE_KEV_BITS=4 ./run-kev.sh kev-4b`. Повторите обе команды проверки с аргументом kev-4b и переключите модель в чате.

Перед переключением клиент запрашивает /v1/models и сверяет имя запуска. Если порт недоступен или на нём другая модель, текущий чат сохраняется. После успешного переключения создаётся чистая сессия. Список режимов включает стартовую модель сервера чата, классификатор и два размера Kev.

## Пример работы

![Kev 0.8B распознаёт запрос возврата и показывает шесть оценок](docs/screenshots/kev.jpg)

На снимке Kev 0.8B в режиме BF16. В этом запросе на возврат A-107 модель присвоила действию refund вероятность 77,8%. Уверенность Kev составила 73,4%. Агент отдельно проверил принадлежность заказа и запросил согласие на возврат 7 920 ₽. Первый запрос после запуска сервера может занять несколько секунд.

## Сравнение

```sh
python3 benchmark.py local
python3 benchmark.py apple
python3 benchmark.py summary
```

[Набор из 108 реплик](intents.tsv) проверяет выбор намерения до уточнения правилами. Сводка включает только завершённые прогоны из [results/routing](results/routing). Для Kev время включает HTTP-проверку имени модели и запрос System One. При отсутствии сервера эксперимент прерывается. Контрактные тесты используют синтетические вероятности и не формируют результаты измерений.

[Результаты и ограничения](REPORT.md#проверка-планировщиков) · [Архитектура](ARCHITECTURE.md)
