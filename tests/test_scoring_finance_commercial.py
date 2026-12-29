from scoring import _commercial_mismatch_warnings, _estimate_net_salary_rub


def test_upper_salary_bound_is_not_treated_as_guaranteed_floor():
    estimated, label, _ = _estimate_net_salary_rub(
        {"salary_to": 450000, "salary_currency": "RUR"},
        "Москва и МО",
    )
    assert estimated is None
    assert "только верхняя граница" in label


def test_lower_salary_bound_remains_the_scoring_basis():
    estimated, _, _ = _estimate_net_salary_rub(
        {
            "salary_from": 200000,
            "salary_to": 450000,
            "salary_currency": "RUR",
            "salary_gross": False,
        },
        "Москва и МО",
    )
    assert estimated == 200000


def test_self_sourced_sponsor_acquisition_is_flagged():
    warnings = _commercial_mismatch_warnings(
        "Самостоятельно находить корпоративных спонсоров и привлекать новых партнёров."
    )
    assert any("холодного привлечения" in warning for warning in warnings)


def test_commission_based_deal_payment_without_fixed_pay_is_flagged():
    warnings = _commercial_mismatch_warnings(
        "Вознаграждение — процент от оплаченных сделок. Частичная занятость."
    )
    assert any("комиссионной" in warning for warning in warnings)


def test_fixed_salary_mention_prevents_commission_only_warning():
    warnings = _commercial_mismatch_warnings(
        "Есть фиксированная часть и дополнительный процент от оплаченных сделок."
    )
    assert not any("комиссионной" in warning for warning in warnings)


def test_explicit_no_cold_calls_is_not_flagged():
    warnings = _commercial_mismatch_warnings(
        "Работа с действующей клиентской базой, без холодных звонков."
    )
    assert not any("холодного привлечения" in warning for warning in warnings)
