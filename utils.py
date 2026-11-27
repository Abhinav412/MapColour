"""Supabase-backed country colors and CSV export."""

import io
import logging
import os

import pandas as pd
from supabase import create_client
from postgrest.exceptions import APIError

import country_catalog

logger = logging.getLogger(__name__)

COLOR_MAPPING = {"Red": "#FF0000", "Green": "#00FF00", "Yellow": "#FFFF00", "White": "#FFFFFF"}


def get_supabase_client():
    return create_client(os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY"))


def load_country_data():
    """Load colors, with a read-only bridge for databases awaiting migration."""
    table = get_supabase_client().table("country_colors")
    migration_required = False
    try:
        rows = table.select("country_id,country_name,color_code,color_name").execute().data
    except APIError as exc:
        if getattr(exc, "code", None) != "42703" or "country_id" not in str(exc):
            raise
        migration_required = True
        rows = table.select("country_name,color_code,color_name").execute().data
    colors = {}
    conflicts = set()
    unknown = []
    for row in rows:
        country_id = country_catalog.resolve_country(row.get("country_name")) if migration_required else row.get("country_id")
        if country_id not in country_catalog.get_catalog()[0]:
            if migration_required:
                unknown.append(str(row.get("country_name")))
                continue
            raise ValueError("Country records contain missing, unknown or duplicate identifiers.")
        if row.get("color_name") not in COLOR_MAPPING or str(row.get("color_code", "")).upper() != COLOR_MAPPING[row["color_name"]]:
            raise ValueError("Country records contain invalid colors.")
        color = {"color": str(row["color_code"]).upper(), "color_name": row["color_name"]}
        if country_id in colors:
            if not migration_required:
                raise ValueError("Country records contain missing, unknown or duplicate identifiers.")
            if colors[country_id] != color:
                conflicts.add(country_id)
        else:
            colors[country_id] = color
    for country_id in conflicts:
        colors.pop(country_id, None)
    issues = []
    if conflicts:
        issues.append("Conflicting colors need review: " + ", ".join(sorted(country_catalog.country_name(cid) for cid in conflicts)))
    if unknown:
        issues.append("Unmatched database countries: " + ", ".join(sorted(unknown)))
    return colors, migration_required, issues


def load_country_colors():
    """Return colors for callers that do not need migration status."""
    return load_country_data()[0]


def _validate(country, color_name=None):
    country_id = country_catalog.resolve_country(country)
    if not country_id:
        raise ValueError("Select a country represented on the map.")
    if color_name is not None and color_name not in COLOR_MAPPING:
        raise ValueError("Select a valid color.")
    return country_id


def _write_country(country, color_name, operation):
    try:
        country_id = _validate(country, color_name)
        table = get_supabase_client().table("country_colors")
        data = {"color_code": COLOR_MAPPING[color_name], "color_name": color_name}
        if operation == "add":
            data.update({"country_id": country_id, "country_name": country_catalog.country_name(country_id)})
            response = table.insert(data).execute()
        else:
            response = table.update(data).eq("country_id", country_id).execute()
        if not response.data:
            return False, "No country was changed. Check that the record exists and database permissions allow updates."
        return True, f"Updated {country_catalog.country_name(country_id)} to {color_name}."
    except ValueError as exc:
        return False, str(exc)
    except Exception:
        logger.exception("Could not save country color")
        return False, "Could not save the country color. Check the database connection and permissions."


def add_country(country, color_name):
    return _write_country(country, color_name, "add")


def update_country_color(country, color_name):
    return _write_country(country, color_name, "update")


def remove_country(country):
    try:
        country_id = _validate(country)
        response = get_supabase_client().table("country_colors").delete().eq("country_id", country_id).execute()
        if not response.data:
            return False, "No country was removed. Check that the record exists and database permissions allow deletion."
        return True, f"Removed {country_catalog.country_name(country_id)}."
    except ValueError as exc:
        return False, str(exc)
    except Exception:
        logger.exception("Could not remove country")
        return False, "Could not remove the country. Check the database connection and permissions."


def export_colors_csv(colors):
    """Return a downloadable snapshot; it is never read back by the app."""
    rows = [{"Country": country_catalog.country_name(country_id), "Identifier": country_id,
             "Color": data["color_name"]} for country_id, data in colors.items()]
    df = pd.DataFrame(rows, columns=["Country", "Identifier", "Color"])
    if not df.empty:
        df = df.sort_values("Country")
    output = io.StringIO(newline="")
    df.to_csv(output, index=False)
    return output.getvalue().encode("utf-8-sig")
