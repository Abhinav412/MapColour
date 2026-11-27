"""Generate the one-time country-ID migration from the reviewed local catalog."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import country_catalog as catalog

names = {value['name']: key for key, value in catalog.get_catalog()[0].items()}
names.update(catalog.ALIASES)
with open('countries.csv', encoding='utf-8', newline='') as source:
    for row in csv.DictReader(source):
        country_id = catalog.resolve_country(row['Countries'])
        if country_id:
            names[row['Countries']] = country_id

def quote(value):
    return "'" + value.replace("'", "''") + "'"

values = ',\n'.join(f"    ({quote(name)}, {quote(code)})" for name, code in sorted(names.items()))
head = '''-- Back up the table first. Run the complete file during a maintenance window,
-- then deploy the app that uses country_id. Existing non-STP colors are preserved.
BEGIN;
LOCK TABLE public.country_colors IN ACCESS EXCLUSIVE MODE;
ALTER TABLE public.country_colors ADD COLUMN country_id text;
CREATE TEMP TABLE country_id_migration_map (country_name text PRIMARY KEY, country_id text NOT NULL) ON COMMIT DROP;
INSERT INTO country_id_migration_map (country_name, country_id) VALUES
'''
tail = ''';
UPDATE public.country_colors AS colors SET country_id = mapping.country_id
FROM country_id_migration_map AS mapping WHERE colors.country_name = mapping.country_name;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.country_colors WHERE country_id IS NULL) THEN
        RAISE EXCEPTION 'Unmapped country names exist; review before retrying';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.country_colors WHERE country_id = 'STP') THEN
        RAISE EXCEPTION 'No Sao Tome and Principe record exists; review before retrying';
    END IF;
    IF EXISTS (SELECT 1 FROM public.country_colors WHERE country_id <> 'STP'
               GROUP BY country_id HAVING count(DISTINCT (color_name, upper(color_code))) > 1) THEN
        RAISE EXCEPTION 'Unexpected conflicting country colors exist; review before retrying';
    END IF;
    IF EXISTS (SELECT 1 FROM public.country_colors WHERE country_id <> 'STP' AND (
        color_name IS NULL OR color_code IS NULL OR NOT (
            (color_name = 'Red' AND upper(color_code) = '#FF0000') OR
            (color_name = 'Green' AND upper(color_code) = '#00FF00') OR
            (color_name = 'Yellow' AND upper(color_code) = '#FFFF00') OR
            (color_name = 'White' AND upper(color_code) = '#FFFFFF')
        )
    )) THEN
        RAISE EXCEPTION 'Invalid country color values exist; review before retrying';
    END IF;
END $$;
-- Keep one row for identical-color aliases and one STP row; other conflicts abort above.
DELETE FROM public.country_colors WHERE ctid IN (
    SELECT row_id FROM (
        SELECT ctid AS row_id, row_number() OVER (
            PARTITION BY country_id ORDER BY (country_name = 'São Tomé and Príncipe') DESC, country_name
        ) AS row_number FROM public.country_colors
    ) AS duplicates WHERE row_number > 1
);
UPDATE public.country_colors SET color_name = 'Green', color_code = '#00FF00' WHERE country_id = 'STP';
UPDATE public.country_colors SET color_code = upper(color_code);
ALTER TABLE public.country_colors ALTER COLUMN country_id SET NOT NULL;
ALTER TABLE public.country_colors ALTER COLUMN color_name SET NOT NULL;
ALTER TABLE public.country_colors ALTER COLUMN color_code SET NOT NULL;
ALTER TABLE public.country_colors ADD CONSTRAINT country_colors_country_id_key UNIQUE (country_id);
ALTER TABLE public.country_colors ADD CONSTRAINT country_colors_valid_color CHECK (
    (color_name = 'Red' AND color_code = '#FF0000') OR
    (color_name = 'Green' AND color_code = '#00FF00') OR
    (color_name = 'Yellow' AND color_code = '#FFFF00') OR
    (color_name = 'White' AND color_code = '#FFFFFF')
);
COMMIT;
'''
path = Path('migrations/001_country_identifiers.sql')
path.parent.mkdir(exist_ok=True)
path.write_text(head + values + tail, encoding='utf-8')
print(f'Created {path} with {len(names)} reviewed name mappings.')
