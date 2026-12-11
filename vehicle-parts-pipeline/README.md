# Vehicle Parts Data Acquisition and Preprocessing Pipeline

This Python project collects vehicle parts listings from PartsforCars in Ireland and prepares them for queries in PostgreSQL. It addresses questions such as “Which parts have a displayed price?” and “Which items have a low-stock warning?” The collection and cleaning scripts run on Windows. The database runs on an Ubuntu VM in Azure.

The saved project snapshot contains **92 discovered category URLs** and **1,141 cleaned product rows**. Of these rows, 1,101 have the status `Price displayed` and 40 have `Call for Price`. These counts describe the saved files. A new collection may return different products, prices and stock messages.

## How the pipeline works

| Stage | Implementation | Output |
| --- | --- | --- |
| Discover categories | [discover_categories.py](src/discover_categories.py) opens the car parts index in Microsoft Edge with Playwright. Beautiful Soup reads the desktop category menu. The script keeps unique category links on the retailer's domain. | `data/raw/category_urls.json` |
| Collect products | The original extractor visited the discovered category URLs and read product names, part numbers, VAT prices, availability and product links from the listings. See the reproduction note below. | `data/processed/partsforcars_products.csv` |
| Fill missing fields | [enrich_missing_values.py](src/enrich_missing_values.py) visits individual product pages for rows with missing values. It looks for the part number, prices, stock message and dispatch text. It fills blanks and saves progress as it goes. | `partsforcars_products_enriched.csv` |
| Extract features | [transform_availability.py](src/transform_availability.py) splits the retailer's stock message into three fields for filtering: `in_stock`, `dispatch_time` and `low_stock_flag`. | `partsforcars_products_availability.csv` |
| Clean records | [clean_products.py](src/clean_products.py) normalises whitespace, parses euro prices with Python's `Decimal`, and removes duplicate records with the same non-empty product URL. | `partsforcars_products_clean.csv` |
| Load the database | [load_database.py](src/load_database.py) skips rows without a URL, creates or updates the table structure, and replaces the table's rows with the cleaned CSV in one database transaction. | `vehicle_parts.public.products` (database, schema and table) |

All CSV files are under `data/processed/`. **Fresh-scrape limitation:** the current local [extract_products.py](src/extract_products.py) contains cleaning code and writes the cleaned CSV. To repeat acquisition from scratch, restore the listing extractor that produced `partsforcars_products.csv`. The remaining stages can run using an existing extraction. Generated files under `data/raw/` and `data/processed/` are excluded by [.gitignore](.gitignore), so a fresh clone also needs a locally obtained input CSV or a working extractor.

## What a product row means

| Fields | Meaning |
| --- | --- |
| `product_name`, `part_number`, `category`, `product_url` | Identify the listing and retain its source. Part numbers are text so leading zeroes can be preserved. The loader uses the URL as the unique product key. |
| `price_vat_included`, `price_vat_excluded`, `price_status` | Store the displayed retail prices in euros and the reason a price may be missing. For example, `€19,76` becomes `19.76`. A listing marked `Call for Price` can have a blank price, stored as SQL `NULL`. An actual `€0.00` stays zero. |
| `availability` | Retains the collected stock wording so the derived fields can be checked against it. |
| `in_stock`, `dispatch_time`, `low_stock_flag` | For `Last few in stock`, the result is `Yes / Not stated / Yes`. For `In stock dispatched in 2 working days`, it is `Yes / 2 working days / No`. A low-stock flag of `No` means the script found no warning. Blank availability gives `Unknown / Not stated / Unknown`. |

The loader maps yes/no flags to PostgreSQL booleans and unknown flags to `NULL`. Dispatch time is a text category. The current parser groups supplier lead times and dispatch estimates together, so use the original availability message when that distinction matters. Product fields also need spot checks: one saved listing ends in `32084` while its extracted part number is `32083`.

## Run on Windows

Run the following PowerShell commands from the **repository root**, the folder containing `src` and `tests`. The project uses a virtual environment named `.venv` in the parent directory. For a new environment:

```powershell
py -m venv ..\.venv
& "..\.venv\Scripts\python.exe" -m pip install playwright beautifulsoup4 psycopg
```

The browser scripts use an installed Microsoft Edge browser. The database scripts use the PostgreSQL client library; on Windows they look in `C:\Program Files\PostgreSQL\18\bin`. The SSH and SQL commands below use Windows OpenSSH and the PostgreSQL 18 command-line client.

### Collect and process

To refresh the category list:

```powershell
& "..\.venv\Scripts\python.exe" ".\src\discover_categories.py"
```

Once `data/processed/partsforcars_products.csv` is available, close the output CSVs in Excel and run:

```powershell
& "..\.venv\Scripts\python.exe" ".\src\enrich_missing_values.py"
& "..\.venv\Scripts\python.exe" ".\src\transform_availability.py"
& "..\.venv\Scripts\python.exe" ".\src\clean_products.py"
```

The enrichment script resumes from its existing enriched CSV. When starting a **new** collection, archive the previous enriched CSV first. Run the stages in order because the cleaner prefers the availability CSV whenever that file exists.

### Load into Azure PostgreSQL

The VM uses Ubuntu 24.04 and PostgreSQL 16. The project database is `vehicle_parts`, owned by `vehicle_app`. The loader connects to `127.0.0.1:5433` on Windows. An SSH tunnel forwards that connection to PostgreSQL on port `5432` inside the VM.

1. In a separate PowerShell tab, replace the example key path, username and host with your VM details. Open the tunnel and leave this tab running.

   ```powershell
   ssh -i "C:\path\to\your-key.pem" -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -N -L 127.0.0.1:5433:127.0.0.1:5432 VM_USER@VM_HOST
   ```

2. In your project tab, check the connection, then load the cleaned CSV. Enter the PostgreSQL password for `vehicle_app` when prompted. **Each successful load replaces the current contents of `public.products`.**

   ```powershell
   & "..\.venv\Scripts\python.exe" ".\src\check_db.py"
   & "..\.venv\Scripts\python.exe" ".\src\load_database.py"
   ```

3. Verify the count **through the tunnel** and compare it with the loader's CSV row count. The saved input had 1,141 rows with a product URL.

   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -p 5433 -U vehicle_app -d vehicle_parts -c "SELECT COUNT(*) FROM public.products;"
   ```

## Testing and assignment evidence

Run the unit tests from the repository root:

```powershell
& "..\.venv\Scripts\python.exe" -m unittest discover -s tests -p test_transformations.py -v
```

[test_transformations.py](tests/test_transformations.py) contains 13 tests: six for price cleaning and seven for availability. They cover decimal commas, thousands separators, missing prices, zero prices, low stock, missing stock text and dispatch times. They run without the retailer website or the VM. **Result on 11 December 2026: all 13 tests passed in the assignment folder** (`Ran 13 tests`, `OK`).

The assignment also requires a frontend–backend integration test. That test and a project frontend are still outstanding in this repository. A suitable test would submit a part number through a search form, query a dedicated test database, and assert that the returned page contains the expected product. The SQL count above verifies a database load only.

## Sources and attributions

| Source or resource | Use and attribution |
| --- | --- |
| [PartsforCars car parts catalogue](https://partsforcars.ie/car-parts) | Source of product facts, prices and availability. Each row retains the listing URL. Reuse of retailer content is subject to the source's terms. |
| [Playwright for Python](https://github.com/microsoft/playwright-python/blob/main/LICENSE) | Browser automation, Microsoft and contributors, Apache License 2.0. |
| [Beautiful Soup 4](https://pypi.org/project/beautifulsoup4/) | HTML parsing, Leonard Richardson and contributors, MIT License. |
| [Python standard library](https://docs.python.org/3/license.html) | CSV/JSON processing, decimal arithmetic, regular expressions, paths and unit testing. Python Software Foundation License Version 2. |
| [Psycopg 3](https://pypi.org/project/psycopg/) | PostgreSQL driver, LGPL-3.0-only. |
| [PostgreSQL](https://www.postgresql.org/about/licence/) | Relational database, PostgreSQL Global Development Group, PostgreSQL License. |
| [Microsoft Azure Virtual Machines](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/quick-create-portal) | Hosting for the Ubuntu database VM. |
| OpenAI ChatGPT / Codex | Assisted with implementation examples, debugging, test preparation and README drafting. |
