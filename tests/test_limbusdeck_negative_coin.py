from bs4 import BeautifulSoup

from src.data_import.limbusdeck_parser import _skill


def make_skill(base, signed_coin, count, shown):
    sign = "+" if signed_coin >= 0 else "-"
    magnitude = abs(signed_coin)

    markup = f"""
    <article>
      <h3>Test Skill</h3>
      <div>
        <div>S 3 Test Skill Copies x 1</div>
        <div>
          Base Power {base}
          Coin x {count} {sign} {magnitude}
          Max {shown}
        </div>
        <div></div>
        <div>Test effect description</div>
      </div>
    </article>
    """

    return _skill(
        BeautifulSoup(markup, "html.parser").article
    )


def test_negative_coin_power():
    result = make_skill(20, -8, 1, 12)

    assert result is not None
    assert result["base_power"] == 20
    assert result["coin_power"] == -8
    assert result["coin_count"] == 1
    assert result["nominal_max_check"] is True


def test_positive_coin_power():
    result = make_skill(6, 7, 1, 13)

    assert result is not None
    assert result["nominal_max_check"] is True


def test_inconsistent_nominal_value_rejected():
    result = make_skill(20, -8, 1, 15)

    assert result is not None
    assert result["nominal_max_check"] is False
