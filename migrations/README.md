# Country color migration and deployment

The app now uses Supabase as its sole live store. `countries.csv` is historical
data; the app and `update_colors.py` cannot import it. The admin download is a
snapshot from Supabase and is not a live data source.

## Before deployment

1. Back up the complete `public.country_colors` table, including all columns,
   using your Supabase backup or export procedure. Verify that the backup can be
   restored. The migration deletes duplicate rows.
2. Schedule a maintenance window and stop all old app instances and other
   writers. The new code needs `country_id`; old writers do not supply it and
   will fail after the migration adds its NOT NULL constraint.
3. Run `001_country_identifiers.sql` as a complete transaction in the Supabase
   SQL editor or an authorized PostgreSQL client. It locks the table; maps the
   reviewed names to identifiers; consolidates identical-color duplicates;
   sets São Tomé and Príncipe to the selected green; and enforces unique IDs
   and valid color values. Other colors are preserved. It aborts on unknown
   names or unexpected color conflicts, so review and resolve those before
   retrying. Never resolve them by importing the historical CSV.
4. Confirm the results and permissions before starting the new app:

   ```sql
   SELECT country_id, country_name, color_name FROM public.country_colors
   WHERE country_id IN ('STP', 'CZE', 'MKD') ORDER BY country_id;
   SELECT count(*) AS rows, count(DISTINCT country_id) AS unique_ids
   FROM public.country_colors;
   ```

   `STP` should occur once and be green; the two counts should match. Check
   that the app's configured database role can read, insert, update and delete
   the intended rows and that public access cannot write. Review table grants
   and RLS policies separately: the app's shared admin password does not itself
   configure database permissions. Keep any privileged Supabase key on the
   server and never embed it in browser code.
5. Deploy the code and `world_countries_simplified.json` together. Verify a
   map view, an authorized admin update and a separate viewer session. Restore
   from the backup if rollback is necessary; deploying the old code alone
   cannot undo the schema or restore deleted duplicate rows.

The app caches successful reads for 30 seconds and refreshes the map and
statistics every 60 seconds in active sessions. A database read failure is
shown to users and disables editing instead of silently displaying CSV data.
