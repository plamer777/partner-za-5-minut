"""Shared test coordinates: the point every nearby scenario centres on."""

# Central Moscow — the anchor for scripted geocode/places responses.
CENTER_LAT, CENTER_LON = 55.7558, 37.6173

# Single-city bbox for co-location tests: one pass, no cross-city noise.
TEST_COLOCATION_CITIES = {"msk": (55.0, 37.0, 56.0, 38.0)}
