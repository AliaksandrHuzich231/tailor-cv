# tailor-cv

Скилл Codex для подготовки PDF-резюме под вакансию. Поддерживает Classic (по умолчанию) и корпоративный шаблон Innowise.

## Установка

После получения доступа к репозиторию выполните в терминале

```sh
git clone https://github.com/AleksanderGuzich/tailor-cv.git ~/.agents/skills/tailor-cv
```

Если папка назначения уже существует, сначала проверьте её содержимое.

Откройте новый чат в Codex. Если скилл не появился, перезапустите Codex. Для генерации нужен Python с зависимостями из requirements.txt. Можно использовать uv.

```sh
cd ~/.agents/skills/tailor-cv
uv run --with-requirements requirements.txt python scripts/render_cv.py --help
```

## Пример

Приложите исходное резюме и описание вакансии в чате и напишите

> $tailor-cv Адаптируй CV под вакансию и подготовь оба варианта PDF.

## Обновление

```sh
git -C ~/.agents/skills/tailor-cv pull --ff-only
```

Храните файлы кандидатов и рабочие данные за пределами репозитория.
