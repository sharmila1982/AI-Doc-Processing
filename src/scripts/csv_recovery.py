"""
CSV Upload Recovery Module
Handles stale CSV upload cache cleanup and recovery mechanisms.
Extracted from app.py for better code organization.
"""

import json
import os
from datetime import datetime, timezone

# ============================================================================
# Configuration
# ============================================================================

CSV_CACHE_DIR = "csv_uploads_cache"
os.makedirs(CSV_CACHE_DIR, exist_ok=True)


# ============================================================================
# Cache Management Functions
# ============================================================================

def get_csv_cache_path():
    """Get the path to the CSV cache file."""
    return os.path.join(CSV_CACHE_DIR, "csv_uploads.json")


def load_csv_cache():
    """Load CSV uploads tracking cache from disk."""
    cache_path = get_csv_cache_path()
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"[WARN] Failed to load CSV cache: {e}")
            return {}
    return {}


def save_csv_cache(cache_data):
    """Save CSV uploads tracking cache to disk."""
    cache_path = get_csv_cache_path()
    try:
        with open(cache_path, "w") as f:
            json.dump(cache_data, f, indent=2)
    except Exception as e:
        print(f"[ERROR] Failed to save CSV cache: {e}")


# ============================================================================
# CSV Recovery Functions
# ============================================================================

def recover_stale_csv_uploads():
    """
    Generic cleanup mechanism to remove old entries from cache.
    Runs on server startup to clean up abandoned/old uploads.
    Removes entries older than 5 minutes regardless of status.
    This keeps the cache lean and prevents it from growing indefinitely.

    Returns:
        dict: Updated cache after cleanup
    """
    cache = load_csv_cache()
    current_time = datetime.now(timezone.utc)
    cleanup_threshold = 300  # 5 minutes in seconds
    entries_removed = 0

    entries_to_remove = []

    for file_uuid, entry in cache.items():
        try:
            created_at = datetime.strptime(entry.get("created_at", ""), '%Y-%m-%d %H:%M:%S')
            # Make it timezone-aware (assume UTC)
            created_at = created_at.replace(tzinfo=timezone.utc)
            time_elapsed = (current_time - created_at).total_seconds()

            if time_elapsed > cleanup_threshold:
                entries_to_remove.append(file_uuid)
                print(
                    f"[CLEANUP] Removing old entry: {file_uuid}, "
                    f"status: {entry.get('status')}, age: {time_elapsed}s"
                )
        except Exception as e:
            print(f"[CLEANUP] Error processing entry {file_uuid}: {e}")

    # Remove old entries
    for file_uuid in entries_to_remove:
        del cache[file_uuid]
        entries_removed += 1

    if entries_removed > 0:
        save_csv_cache(cache)
        print(f"[CLEANUP] Removed {entries_removed} old entries from cache")

    return cache


def cleanup_by_age(max_age_seconds: int = 300):
    """
    Clean up CSV cache entries older than specified age.

    Args:
        max_age_seconds: Maximum age in seconds (default: 300 = 5 minutes)

    Returns:
        dict: Updated cache after cleanup
    """
    cache = load_csv_cache()
    current_time = datetime.now(timezone.utc)
    entries_removed = 0
    entries_to_remove = []

    for file_uuid, entry in cache.items():
        try:
            created_at = datetime.strptime(entry.get("created_at", ""), '%Y-%m-%d %H:%M:%S')
            created_at = created_at.replace(tzinfo=timezone.utc)
            time_elapsed = (current_time - created_at).total_seconds()

            if time_elapsed > max_age_seconds:
                entries_to_remove.append(file_uuid)
        except Exception as e:
            print(f"[CLEANUP] Error processing entry {file_uuid}: {e}")

    for file_uuid in entries_to_remove:
        del cache[file_uuid]
        entries_removed += 1

    if entries_removed > 0:
        save_csv_cache(cache)
        print(f"[CLEANUP] Removed {entries_removed} entries older than {max_age_seconds}s")

    return cache


def cleanup_by_status(status: str):
    """
    Clean up CSV cache entries with a specific status.

    Args:
        status: Status to filter by (e.g., "failed", "completed")

    Returns:
        dict: Updated cache after cleanup
    """
    cache = load_csv_cache()
    entries_removed = 0
    entries_to_remove = []

    for file_uuid, entry in cache.items():
        if entry.get("status") == status:
            entries_to_remove.append(file_uuid)

    for file_uuid in entries_to_remove:
        del cache[file_uuid]
        entries_removed += 1

    if entries_removed > 0:
        save_csv_cache(cache)
        print(f"[CLEANUP] Removed {entries_removed} entries with status '{status}'")

    return cache


def get_cache_stats():
    """
    Get statistics about the CSV cache.

    Returns:
        dict: Cache statistics including total entries, by status, and by age
    """
    cache = load_csv_cache()
    current_time = datetime.now(timezone.utc)

    stats = {
        "total_entries": len(cache),
        "by_status": {},
        "by_age": {
            "under_5min": 0,
            "5_to_30min": 0,
            "30min_to_1hr": 0,
            "over_1hr": 0
        }
    }

    for file_uuid, entry in cache.items():
        # Count by status
        status = entry.get("status", "unknown")
        stats["by_status"][status] = stats["by_status"].get(status, 0) + 1

        # Count by age
        try:
            created_at = datetime.strptime(entry.get("created_at", ""), '%Y-%m-%d %H:%M:%S')
            created_at = created_at.replace(tzinfo=timezone.utc)
            age_seconds = (current_time - created_at).total_seconds()

            if age_seconds < 300:
                stats["by_age"]["under_5min"] += 1
            elif age_seconds < 1800:
                stats["by_age"]["5_to_30min"] += 1
            elif age_seconds < 3600:
                stats["by_age"]["30min_to_1hr"] += 1
            else:
                stats["by_age"]["over_1hr"] += 1
        except Exception:
            pass

    return stats


# ============================================================================
# Initialization
# ============================================================================

def initialize():
    """Initialize CSV recovery module on startup."""
    print("[CSV Recovery] Initializing CSV cache recovery...")
    os.makedirs(CSV_CACHE_DIR, exist_ok=True)
    recover_stale_csv_uploads()
    stats = get_cache_stats()
    print(f"[CSV Recovery] Cache stats: {stats}")


if __name__ == "__main__":
    # Test the module
    print("CSV Recovery Module Test")
    print("-" * 50)
    initialize()
    stats = get_cache_stats()
    print(f"\nCache Statistics:\n{json.dumps(stats, indent=2)}")
