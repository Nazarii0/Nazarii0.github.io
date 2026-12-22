# Сканер букмекерських вилок

Програма цілодобово збирає коефіцієнти, знаходить той самий матч у різних конторах, рахує вилки й віддає їх сторінці `#arb` на сайті. Ставок сама не робить і паролів від контор не просить.

## Запуск на сервері
Потрібен сервер з Ubuntu, 1 ГБ памʼяті та [Docker](https://docs.docker.com/engine/install/ubuntu/). Порти 80 і 443 мають бути вільні.

```bash
git clone https://github.com/nazarii0/nazarii0.github.io && cd nazarii0.github.io/scanner
cp config.example.toml config.toml
cp .env.example .env
nano .env          # ключі та ARB_DOMAIN, напр. 1-2-3-4.sslip.io
nano config.toml   # enabled = true для джерел, на які є ключ
docker compose up -d --build
```

Перевірка: відкрий `https://<ARB_DOMAIN>/api/health`. Потім впиши цю адресу в `data/arb.json` сайту: `{"api": "https://<ARB_DOMAIN>"}`.

- Лог: `docker compose logs -f arb`
- Після зміни налаштувань: `docker compose up -d --force-recreate`
- Оновлення: `git pull && docker compose up -d --build`

## Спробувати на компʼютері
```bash
pip install -r requirements.txt
python -m arb --demo --config config.example.toml    # вигадані дані, http://127.0.0.1:8090/api/arbs
```

## Джерела
| Джерело | Ключ | Стан |
|---|---|---|
| Odds-API.io | платний | написано за документацією, на живих даних ще не перевірено |
| The Odds API | є безкоштовний тариф | так само |
| Cloudbet | від контори | так само; ліцензії в Україні немає |
| SX Bet | від біржі | так само; ліцензії в Україні немає |
| Betking, GGBET, VBET, Beton напряму | – | ще не досліджено, які дані віддають їхні сайти |

Нова контора: клас у `arb/sources/` з методом `jobs()`, який повертає `Event` з `Quote`, і рядок у `SOURCES` (`arb/__main__.py`).

## Правила, від яких залежать гроші
- Основний час і матч з овертаймом ніколи не змішуються.
- Непевний збіг назв або два схожі матчі: не склеюємо.
- Старий коефіцієнт зникає сам (180 с до матчу, 12 с у лайві).
- Футбольна фора в лайві вимкнена: контори рахують її по-різному.
- Комісія біржі врахована. Прибуток від 12% позначається підозрілим.
- `data/history.csv` (у томі `arb-data`) записує, скільки жила кожна вилка: з цього видно, чи встигаєш ставити.

Тести: `pip install pytest && python -m pytest`
