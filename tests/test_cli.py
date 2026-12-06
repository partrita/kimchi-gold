import json
import tomllib
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from kimchi_gold import cli
from kimchi_gold.data_models import GoldPriceData

HEADER = [
    "날짜",
    "국내금(원/g)",
    "국제금(달러/온스)",
    "환율(원/달러)",
    "김치프리미엄(원/g)",
    "김치프리미엄(%)",
]


def _write_csv(path, premiums, domestic=140000.0):
    rows = []
    dates = pd.date_range("2026-01-01", periods=len(premiums), freq="D")
    for date, premium in zip(dates, premiums):
        rows.append(
            [
                date.strftime("%Y-%m-%d"),
                f"{domestic:.2f}",
                "3300.00",
                "1330.00",
                f"{premium / 100 * 140000.0:.2f}",
                f"{premium:.2f}",
            ]
        )
    path.write_text(
        "\n".join([",".join(HEADER)] + [",".join(row) for row in rows]) + "\n",
        encoding="utf-8",
    )
    return path


def test_parser_accepts_every_subcommand():
    parser = cli.build_parser()

    for name in ("check", "collect", "backtest", "optimal", "outlier"):
        assert parser.parse_args([name]).command == name


def test_parser_rejects_unknown_subcommand():
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["unknown"])


def test_version_option(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])

    assert exit_info.value.code == 0
    assert "kimchi-gold" in capsys.readouterr().out


def test_check_prints_current_price(capsys):
    gold_data = GoldPriceData(
        domestic_price=150000.0,
        international_price=3300.0,
        usd_krw_rate=1330.0,
        international_krw_per_g=141060.0,
        kimchi_premium_amount=8940.0,
        kimchi_premium_percent=6.34,
    )

    with patch.object(cli, "fetch_current_gold_market_data", return_value=gold_data):
        assert cli.main(["check"]) == 0

    output = capsys.readouterr().out
    assert "김치 프리미엄" in output
    assert "6.34" in output


def test_collect_skips_today_by_default(capsys):
    with patch.object(
        cli, "collect_and_save_current_gold_market_data", return_value=True
    ) as collect_mock:
        assert cli.main(["collect"]) == 0

    collect_mock.assert_called_once_with(skip_if_data_already_exists=True)
    assert "완료" in capsys.readouterr().out


def test_collect_force_flag(capsys):
    with patch.object(
        cli, "collect_and_save_current_gold_market_data", return_value=True
    ) as collect_mock:
        assert cli.main(["collect", "--force"]) == 0

    collect_mock.assert_called_once_with(skip_if_data_already_exists=False)


def test_collect_failure_returns_one(capsys):
    with patch.object(
        cli, "collect_and_save_current_gold_market_data", return_value=False
    ):
        assert cli.main(["collect"]) == 1

    assert "실패" in capsys.readouterr().out


def test_backtest_runs_with_custom_data(tmp_path, capsys):
    data_file = _write_csv(tmp_path / "log.csv", [0.0] * 10 + [5.0, 0.0] * 10)

    assert cli.main(["backtest", "--data", str(data_file), "--investment", "500000"]) == 0

    assert "백테스팅 결과" in capsys.readouterr().out


def test_backtest_reports_missing_file(tmp_path, capsys):
    assert cli.main(["backtest", "--data", str(tmp_path / "missing.csv")]) == 2

    assert "Data file not found" in capsys.readouterr().out


def test_backtest_rejects_bad_investment(tmp_path, capsys):
    data_file = _write_csv(tmp_path / "log.csv", [0.0] * 10)

    assert cli.main(["backtest", "--data", str(data_file), "--investment", "0"]) == 2

    assert "Investment must be" in capsys.readouterr().out


def test_backtest_rejects_bad_start_date(tmp_path, capsys):
    data_file = _write_csv(tmp_path / "log.csv", [0.0] * 10)

    assert cli.main(
        ["backtest", "--data", str(data_file), "--start-date", "2026-13-01"]
    ) == 2

    assert "Invalid date format" in capsys.readouterr().out


def test_optimal_runs_with_custom_data(tmp_path, capsys):
    data_file = _write_csv(tmp_path / "log.csv", [0.0, 2.0, -2.0] * 8)

    exit_code = cli.main(
        [
            "optimal",
            "--data",
            str(data_file),
            "--min-threshold",
            "1.0",
            "--max-threshold",
            "2.0",
            "--step",
            "1.0",
        ]
    )

    assert exit_code == 0
    assert "최적화 결과" in capsys.readouterr().out


def test_optimal_rejects_zero_step(tmp_path, capsys):
    data_file = _write_csv(tmp_path / "log.csv", [0.0] * 10)

    exit_code = cli.main(
        ["optimal", "--data", str(data_file), "--step", "0"]
    )

    assert exit_code == 2
    assert "Step size" in capsys.readouterr().out


def test_outlier_prints_json(tmp_path, capsys):
    premiums = [0.5, 1.0, 1.5, 2.0] * 10 + [30.0]
    data_file = _write_csv(tmp_path / "log.csv", premiums)

    assert cli.main(["outlier", "--data", str(data_file), "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["is_outlier"] is True
    assert payload["latest_value"] == pytest.approx(30.0)


def test_outlier_prints_text(tmp_path, capsys):
    premiums = [0.5, 1.0, 1.5, 2.0] * 10
    data_file = _write_csv(tmp_path / "log.csv", premiums)

    assert cli.main(["outlier", "--data", str(data_file)]) == 0

    output = capsys.readouterr().out
    assert "정상 범위" in output
    assert "판단" in output


def test_outlier_reports_insufficient_data(tmp_path, capsys):
    data_file = _write_csv(tmp_path / "log.csv", [1.0, 2.0, 3.0])

    assert cli.main(["outlier", "--data", str(data_file)]) == 1

    assert "데이터가 부족" in capsys.readouterr().out


def test_pyproject_declares_the_command():
    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))

    scripts = pyproject["project"]["scripts"]
    assert scripts["kimchi-gold"] == "kimchi_gold.cli:main"
    # The old commands stay for backward compatibility.
    assert {"check", "backtest", "optimal_threshold"} <= set(scripts)
