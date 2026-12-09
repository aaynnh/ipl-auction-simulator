"""Shared loading helpers. Everything reads straight from the supplied zip, so nothing needs extracting."""
import io, re, unicodedata, zipfile, difflib
import pandas as pd

DATA_FILES = {
    'auctions': 'data/auctions.csv',
    'features': 'data/model_features.csv',
    'stats': 'data/player_match_stats.csv',
    'name_matches': 'data/name_matches.csv',
}


def read_zip_csv(zip_path, member, **kw):
    with zipfile.ZipFile(zip_path) as z:
        with z.open(member) as fh:
            return pd.read_csv(io.BytesIO(fh.read()), low_memory=False, **kw)


def load_all(zip_path):
    return {k: read_zip_csv(zip_path, v) for k, v in DATA_FILES.items()}


def norm_name(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'[^a-z\s]', ' ', s.replace('-', ' '))
    return s.split()


def first_names_conflict(a, b):
    """True when two auction spellings cannot be the same person because their full first names differ.
    Initials-only first names (e.g. 'K', 'KS') never conflict. Spelling variants (Axar/Akshar) do not conflict."""
    ta, tb = norm_name(a), norm_name(b)
    if len(ta) < 2 or len(tb) < 2:
        return False
    if set(ta) <= set(tb) or set(tb) <= set(ta):      # 'Vinay Kumar' vs 'Ranganath Vinay Kumar'
        return False
    fa, fb = ta[0], tb[0]
    if len(fa) <= 3 or len(fb) <= 3:
        return False
    return difflib.SequenceMatcher(None, fa, fb).ratio() < 0.7
