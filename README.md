# Smart Shopping List

Create categorized shopping lists and mark purchased items. Items
are stored in `items.json` next to the code. Use it from the command
line or from the web app below. Demo data (a weekly shop across
several categories, one item already bought) is shipped in
`items.json` so the list is not empty on first run.

## Setup

```bash
cd smart-shopping-list
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Web app

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The web app covers
every CLI feature: add items to named lists, list with list/category/
purchased filters, tick items off as bought (and untick them), edit
and delete items, and clear all purchased items. Prices are optional;
when given, the page shows the estimated cost of what is still to
buy. Set the `PORT` environment variable to run on a different port.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests in `tests/` cover the service layer in `shopping.py`:
adding items, quantity/price validation, filters and ordering,
list names and stats, purchased toggling, clearing purchased items,
editing, deleting and corrupted data files.

## Architecture

- `shopping.py` — the service layer: shopping-list rules,
  validation, totals and storage (typed functions, `ShoppingError`
  on bad input). The `cmd_*` functions at the bottom are thin
  command-line wrappers around it.
- `app.py` — the Flask web UI: thin routes that validate HTTP input
  and call the service. No shopping rules live in the routes.
- `templates/` + `static/` — the web pages and the shared design
  system (same layout, colors and components as the other projects).
- `items.json` — the data file (created on first use).

## Command line

```bash
cd smart-shopping-list
python3 shopping.py --help
```

## Commands

### Add an item

```bash
python3 shopping.py add Milk --quantity 2 --unit litre --category dairy --price 180
python3 shopping.py add Rice --quantity 5 --unit kg --list "Monthly shop" --price 220 --note Basmati
```

Options: `--quantity N` (default 1), `--unit TEXT`, `--category`
(default groceries), `--list NAME` (default "Weekly shop"),
`--price N` (optional), `--note TEXT`.

### List items

```bash
python3 shopping.py list
python3 shopping.py list --list "Monthly shop"
python3 shopping.py list --category dairy --purchased no
```

### Mark items bought / not bought

```bash
python3 shopping.py buy 1
python3 shopping.py unbuy 1
```

### Clear purchased items

```bash
python3 shopping.py clear
python3 shopping.py clear --list "Weekly shop"
```

### Edit an item

```bash
python3 shopping.py edit 1 --quantity 3 --price 200
python3 shopping.py edit 1 --list "Monthly shop" --clear-price
```

### Delete an item

```bash
python3 shopping.py delete 2
```

### Statistics and lists

```bash
python3 shopping.py stats
python3 shopping.py stats --list "Weekly shop"
python3 shopping.py lists
```

## Data

Items are saved in `items.json` in this folder. Each item has an id,
name, quantity, unit, category, list name, optional price per unit,
optional note, a purchased flag and the date it was added.
