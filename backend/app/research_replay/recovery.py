"""Read-only vault inspection for local maintenance and operator diagnostics."""
from .storage import HistoricalStorage, ManifestVersionError
from .validation import MAX_BYTES as MAX_DATASET_BYTES


def inventory(fd):
    return HistoricalStorage._entries(fd)


def validated_counts(path, fd, groups, check_time):
    count = verified = 0
    for _, _, _, manifest in HistoricalStorage(path)._datasets(fd, groups["json"]):
        check_time()
        count += 1
        verified += manifest is not None
    return {"datasets": count, "verified_manifests": verified, "legacy_datasets": count - verified,
            "pending_manifests": 0}
