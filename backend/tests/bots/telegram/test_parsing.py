"""Command and callback payload parsing."""

from app.bots.telegram.parsing.callbacks import parse_tracking_callback
from app.bots.telegram.parsing.commands import (
    parse_start_payload,
    parse_track_code,
    split_command,
)


def test_split_command_extracts_name_and_args():
    assert split_command("/track abc12345") == ("track", ["abc12345"])
    assert split_command("/list@mybot x") == ("list", ["x"])
    assert split_command("") == ("", [])


def test_parse_track_code_accepts_code_and_deep_link_form():
    assert parse_track_code(["abc12345"]) == "abc12345"
    assert parse_track_code(["trk_abc12345"]) == "abc12345"
    assert parse_track_code([]) is None
    assert parse_track_code(["!!bad!!"]) is None


def test_parse_start_payload_reads_only_trk_links():
    assert parse_start_payload("/start trk_abc12345") == "abc12345"
    assert parse_start_payload("/start other") is None
    assert parse_start_payload("/start") is None


def test_parse_tracking_callback_variants():
    assert parse_tracking_callback("trk:st:abc12345") == ("st", "abc12345")
    assert parse_tracking_callback("trk:del:abc12345") == ("del", "abc12345")
    assert parse_tracking_callback("trk:list") == ("list", "")
    assert parse_tracking_callback("foreign:x") is None
    assert parse_tracking_callback("trk:") is None
    assert parse_tracking_callback("trk:st:") is None
