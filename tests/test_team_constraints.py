
from src.recommender.combinatorial_optimizer import optimize_build


def test_seven_unique_active_sinners():
    teams = optimize_build(
        profile_id="bleed",
        team_size=7,
        top_teams=1,
        include_ego=False,
    )

    assert teams, "Оптимізатор не повернув жодної команди"

    team = teams[0]
    members = team.member_details
    sinners = [member.sinner for member in members]

    assert len(members) == 7, (
        f"Очікується 7 учасників, отримано {len(members)}"
    )

    assert len(set(sinners)) == 7, (
        f"Знайдено повторення грішників: {sinners}"
    )

    assert "UNKNOWN_FROM_SOURCE" not in sinners, (
        "У команді залишився нерозпізнаний грішник"
    )

def test_fixed_identity_remains_in_team():
    fixed_id = "the_manager_of_la_manchaland_don_quixote"

    teams = optimize_build(
        profile_id="bleed",
        team_size=7,
        top_teams=1,
        include_ego=False,
        fixed_identity_ids=[fixed_id],
    )

    assert teams, "Оптимізатор не повернув команду"

    members = teams[0].member_details
    sinners = [member.sinner for member in members]
    names = [member.display_name for member in members]

    assert len(members) == 7
    assert len(set(sinners)) == 7

    assert "The Manager of La Manchaland Don Quixote" in names, (
        "Фіксована Identity зникла з команди"
    )

    assert "UNKNOWN_FROM_SOURCE" not in sinners

def test_three_fixed_identities_remain_in_team():
    fixed_ids = [
        "the_manager_of_la_manchaland_don_quixote",
        "the_princess_of_la_manchaland_rodion",
        "the_prince_of_la_manchaland_meursault",
    ]

    teams = optimize_build(
        profile_id="bleed",
        team_size=7,
        top_teams=1,
        include_ego=False,
        fixed_identity_ids=fixed_ids,
    )

    assert teams, "Оптимізатор не повернув команду"

    members = teams[0].member_details
    sinners = [member.sinner for member in members]
    names = {member.display_name for member in members}

    assert len(members) == 7
    assert len(set(sinners)) == 7

    expected_names = {
        "The Manager of La Manchaland Don Quixote",
        "The Princess of La Manchaland Rodion",
        "The Prince of La Manchaland Meursault",
    }

    assert expected_names.issubset(names), (
        "Не всі зафіксовані Identity залишилися в команді"
    )


def test_duplicate_sinner_fixed_identities_rejected():
    fixed_ids = [
        "the_manager_of_la_manchaland_don_quixote",
        "the_manager_of_la_manchaland_don_quixote",
    ]

    try:
        optimize_build(
            profile_id="bleed",
            team_size=7,
            top_teams=1,
            include_ego=False,
            fixed_identity_ids=fixed_ids,
        )
    except ValueError:
        return

    raise AssertionError(
        "Оптимізатор не відхилив дубльовану Identity"
    )

def test_different_identities_same_sinner_rejected():
    fixed_ids = [
        "the_manager_of_la_manchaland_don_quixote",
        "blade_lineage_salsu_don_quixote",
    ]

    try:
        optimize_build(
            profile_id="bleed",
            team_size=7,
            top_teams=1,
            include_ego=False,
            fixed_identity_ids=fixed_ids,
        )
    except ValueError as error:
        assert "Multiple fixed identities for sinner" in str(error), (
            f"Неочікувана причина відхилення: {error}"
        )
        return

    raise AssertionError(
        "Оптимізатор дозволив дві Identity одного грішника"
    )
