import unittest
from unittest.mock import MagicMock, patch
from postgrest.exceptions import APIError

import country_catalog
import regions
import utils


class CountryIdentityTests(unittest.TestCase):
    def test_aliases_and_regions_use_the_same_identifier(self):
        for names in (("Czech Republic", "Czechia"), ("Eswatini", "eSwatini"),
                      ("Guinea Bissau", "Guinea-Bissau"), ("Bahamas", "The Bahamas")):
            self.assertEqual(country_catalog.resolve_country(names[0]), country_catalog.resolve_country(names[1]))
        self.assertEqual(regions.get_region("eSwatini"), "Africa")
        self.assertEqual(regions.get_region("East Timor"), "South East Asia")
        self.assertEqual(regions.get_region("The Bahamas"), "North America")

    def test_catalog_covers_every_map_feature(self):
        self.assertEqual(len(country_catalog.get_catalog()[0]), 258)
        for country_id, entry in country_catalog.get_catalog()[0].items():
            self.assertEqual(country_catalog.resolve_country(entry["name"]), country_id)

    def test_sao_tome_aliases_share_preferred_display_name(self):
        for name in ("São Tomé and Príncipe", "Sao Tome and Principe", "São Tomé and Principe"):
            self.assertEqual(country_catalog.resolve_country(name), "STP")
        self.assertEqual(country_catalog.country_name("STP"), "São Tomé and Príncipe")

    def test_duplicate_database_identifiers_are_rejected(self):
        client = MagicMock()
        client.table.return_value.select.return_value.execute.return_value.data = [
            {"country_id": "CZE", "country_name": "Czechia", "color_code": "#FF0000", "color_name": "Red"},
            {"country_id": "CZE", "country_name": "Czech Republic", "color_code": "#00FF00", "color_name": "Green"},
        ]
        with patch.object(utils, "get_supabase_client", return_value=client):
            with self.assertRaises(ValueError):
                utils.load_country_colors()

    def test_legacy_database_is_read_only_and_conflicting_colors_are_excluded(self):
        client = MagicMock()
        table = client.table.return_value
        new_query = MagicMock()
        new_query.execute.side_effect = APIError({"message": "column country_colors.country_id does not exist", "code": "42703"})
        old_query = MagicMock()
        old_query.execute.return_value.data = [
            {"country_name": "Czechia", "color_code": "#00FF00", "color_name": "Green"},
            {"country_name": "Czech Republic", "color_code": "#00ff00", "color_name": "Green"},
            {"country_name": "São Tomé and Príncipe", "color_code": "#FF0000", "color_name": "Red"},
            {"country_name": "Sao Tome and Principe", "color_code": "#FFFF00", "color_name": "Yellow"},
        ]
        table.select.side_effect = [new_query, old_query]
        with patch.object(utils, "get_supabase_client", return_value=client):
            colors, migration_required, issues = utils.load_country_data()
        self.assertTrue(migration_required)
        self.assertEqual(colors["CZE"]["color_name"], "Green")
        self.assertNotIn("STP", colors)
        self.assertTrue(any("São Tomé and Príncipe" in issue for issue in issues))
        table.insert.assert_not_called()
        table.update.assert_not_called()
        table.delete.assert_not_called()

    def test_unrelated_database_errors_do_not_use_legacy_fallback(self):
        client = MagicMock()
        client.table.return_value.select.return_value.execute.side_effect = APIError({"message": "permission denied", "code": "42501"})
        with patch.object(utils, "get_supabase_client", return_value=client):
            with self.assertRaises(APIError):
                utils.load_country_data()
        self.assertEqual(client.table.return_value.select.call_count, 1)

    def test_edit_targets_database_identifier(self):
        client = MagicMock()
        table = client.table.return_value
        table.update.return_value.eq.return_value.execute.return_value.data = [{"country_id": "CZE"}]
        with patch.object(utils, "get_supabase_client", return_value=client):
            success, _ = utils.update_country_color("Czechia", "Green")
        self.assertTrue(success)
        table.update.return_value.eq.assert_called_once_with("country_id", "CZE")
        self.assertEqual(table.update.call_args.args[0]["color_name"], "Green")

    def test_no_matching_record_does_not_report_success(self):
        client = MagicMock()
        client.table.return_value.update.return_value.eq.return_value.execute.return_value.data = []
        with patch.object(utils, "get_supabase_client", return_value=client):
            success, _ = utils.update_country_color("CZE", "Green")
        self.assertFalse(success)

    def test_add_inserts_with_identifier_and_does_not_upsert(self):
        client = MagicMock()
        table = client.table.return_value
        table.insert.return_value.execute.return_value.data = [{"country_id": "STP"}]
        with patch.object(utils, "get_supabase_client", return_value=client):
            success, _ = utils.add_country("Sao Tome and Principe", "Green")
        self.assertTrue(success)
        self.assertEqual(table.insert.call_args.args[0]["country_id"], "STP")
        table.upsert.assert_not_called()

    def test_load_rejects_records_without_an_identifier(self):
        client = MagicMock()
        client.table.return_value.select.return_value.execute.return_value.data = [
            {"country_name": "Czechia", "color_code": "#00FF00", "color_name": "Green"}
        ]
        with patch.object(utils, "get_supabase_client", return_value=client):
            with self.assertRaises(ValueError):
                utils.load_country_colors()

    def test_csv_export_is_a_snapshot(self):
        data = utils.export_colors_csv({"STP": {"color_name": "Green"}}).decode("utf-8-sig")
        self.assertIn("São Tomé and Príncipe,STP,Green", data)


if __name__ == "__main__":
    unittest.main()
