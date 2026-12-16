from pathlib import Path


def test_bots_roster_has_accessible_team_activation_control():
    text = Path('web/bots-roster.js').read_text(encoding='utf-8')

    assert 'Start team chat' in text
    assert 'aria-describedby' in text
    assert 'mcArmTeamChat' in text
    assert 'Designate a roster manager before starting a team chat' in text


def test_app_sends_explicit_team_flag_and_reflects_team_mode():
    text = Path('web/app.js').read_text(encoding='utf-8')

    assert 'function teamModeActive()' in text
    assert 'teamModeBadge' in text
    assert 'team:teamModeActive()' in text
    assert "e.type==='team_session'" in text
    assert 'c.team' in text
    assert 'Message the manager-led team' in text
