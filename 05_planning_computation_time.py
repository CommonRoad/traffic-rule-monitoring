import argparse
import concurrent.futures
import copy
import csv
import logging
import statistics
from pathlib import Path
from typing import List, Tuple

import crmonitor
import numpy as np
from commonroad_rp.utility.config import ReactivePlannerConfiguration
from func_timeout import FunctionTimedOut, func_timeout
from tabulate import tabulate

from evaluation.common.config import (
    EvalConfig,
    activated_intersection_rule_set,
    activated_interstate_rule_set,
    configs,
    trace_step_sizes,
)
from evaluation.common.cutoff import FAILED_CELL, format_cell
from evaluation.common.scenario_eval import load_pred_costs
from evaluation.planning.rp_planner import run_planner_cr_scenario_result


def evaluate(
    sc_path: Path,
    conf: EvalConfig,
    rule_set: List[str],
    timeout: int = 600,
    repetitions: int = 5,
) -> Tuple[str, Tuple[int, int] | None]:
    """Median computation time over the successful repetitions as table cell, and the verdict statistics of the rule
    monitor (computed verdicts over all planning cycles, peak stored verdicts) of the last successful repetition."""
    print(f"Evaluating scenario {sc_path} - {conf}")

    computation_times = []
    verdicts = None
    for _ in range(repetitions):
        config_path = Path(__file__).parent / f"configurations/planning/{sc_path.stem}.yaml"

        rp_config = ReactivePlannerConfiguration.load(config_path, str(sc_path))
        rp_config.monitor.activated_traffic_rules = rule_set
        rp_config.debug.complete_rule_eval = conf.complete_rule_eval
        rp_config.debug.complete_collision_eval = conf.complete_collision_eval
        rp_config.monitor.trace_step = list(trace_step_sizes) if conf.iterative_eval else [1]
        rp_config.monitor.short_circuiting = conf.short_circuiting
        rp_config.monitor.hydra_reordering = (
            True  # we need to set this to True to also set a bad reordering for demonstration purposes
        )
        rp_config.monitor.formula_evaluation_mode = (
            crmonitor.FormulaEvaluationMode.globally_early_termination.name
            if conf.early_termination
            else crmonitor.FormulaEvaluationMode.globally.name
        )
        rp_config.monitor.formula_evaluation_mode_val = crmonitor.FormulaEvaluationMode[
            rp_config.monitor.formula_evaluation_mode
        ]
        rp_config.monitor.hydra_connected_evaluation = conf.connected_eval
        rp_config.monitor.performance_measurement = False
        data = load_pred_costs(conf.reordering, rule_set, Path(__file__).parent)
        rp_config.monitor.predicate_cost = {
            key: [value["cost"], value["probability"]] for key, value in data.get("predicateCost", {}).items()
        }
        try:
            rp_config.update()
            res = func_timeout(
                timeout,
                run_planner_cr_scenario_result,
                args=(rp_config,),
            )
            if res is None:
                logging.error(f"No computation time returned for scenario {str(sc_path)} with config {conf.name}.")
            else:
                computation_times.append(res.median_comp_time)
                verdicts = (res.num_evaluations, res.num_stored_verdicts)
        except FunctionTimedOut:
            logging.error(
                f"Timout during evaluating of scenario {str(rp_config.scenario.scenario_id)} with config {str(conf)}."
            )
        except Exception:
            logging.error(f"Error evaluating predicate scenario from path {str(sc_path)} with config {str(conf)}.")
    # timeouts and errors are kept out of the median and reported as x if no repetition succeeded
    if not computation_times:
        return FAILED_CELL, None
    return format_cell(statistics.median(computation_times)), verdicts


def eval_scenario(
    config_settings: List[Tuple],
    max_workers: int = 24,
    timeout: int = 1200,
    repetitions: int = 5,
    max_config: int = 6,
) -> Tuple[np.ndarray, List[List]]:
    """Computation times per scenario and configuration, and the verdict statistics as rows
    (scenario, configuration, computed verdicts, peak stored verdicts); "*" marks the complete evaluation."""
    res = np.array(["Scenario Name"] + [conf.name for conf in configs[1:7]], dtype=object).reshape(1, -1)
    verdict_rows = []

    evaluations = []
    for base_idx, setting in enumerate(config_settings):
        scenario_path, activated_traffic_rule_sets = setting
        res = np.append(
            res,
            np.array(
                [
                    str(scenario_path.stem),
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                ]
            ).reshape(1, -1),
            axis=0,
        )
        res = np.append(
            res,
            np.array(
                [
                    str(scenario_path.stem) + "*",
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                ]
            ).reshape(1, -1),
            axis=0,
        )
        for idx, eval_config in enumerate(configs[1:7]):
            if idx >= max_config:
                # only run up to C{max_config}
                continue
            # only show first case for simple scenario due to computation time
            if "ZAM_Augmentation" in str(scenario_path):
                conf_copy = copy.deepcopy(eval_config)
                conf_copy.complete_rule_eval = True
                conf_copy.complete_collision_eval = True
                evaluations.append(
                    (
                        scenario_path,
                        activated_traffic_rule_sets,
                        (base_idx + 1) * 2 - 1,
                        conf_copy,
                        idx,
                    )
                )
            evaluations.append(
                (
                    scenario_path,
                    activated_traffic_rule_sets,
                    (base_idx + 1) * 2,
                    eval_config,
                    idx,
                )
            )

    with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as executor:
        future_to_conf = {
            executor.submit(evaluate, conf[0], conf[3], conf[1], timeout, repetitions): conf for conf in evaluations
        }
        for future in concurrent.futures.as_completed(future_to_conf):
            conf = future_to_conf[future]
            cell, verdicts = future.result()
            res[conf[2], conf[4] + 1] = cell
            verdict_rows.append([res[conf[2], 0], conf[3].name, *(verdicts if verdicts is not None else (None, None))])

    verdict_rows.sort(key=lambda row: (row[0], row[1]))
    return res, verdict_rows


scenario_configs = [
    (
        Path(__file__).parent / "scenarios/motivating_examples" / "USA_US101-22_5_T-1.xml",
        activated_interstate_rule_set,
    ),
    (
        Path(__file__).parent / "scenarios/motivating_examples" / "ZAM_Augmentation-1_1_T-1.xml",
        activated_interstate_rule_set,
    ),
    (
        Path(__file__).parent / "scenarios/planning" / "USA_US101-14_7_T-1.xml",
        activated_interstate_rule_set,
    ),
    (
        Path(__file__).parent / "scenarios/planning/intersection/DEU_Salzwedel-107/" / "DEU_Salzwedel-107_1_T-7.pb",
        activated_intersection_rule_set,
    ),
    (
        Path(__file__).parent / "scenarios/planning/intersection/USA_Peach-4/" / "USA_Peach-4_9_T-1.pb",
        activated_intersection_rule_set,
    ),
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate predicates on scenarios.")
    parser.add_argument("--threads", type=int, default=1, help="Number of parallel workers.")
    parser.add_argument("--timeout", type=int, default=1200, help="Timeout in seconds.")
    parser.add_argument(
        "--repetitions",
        type=int,
        default=1,
        help="Number of full planning runs per configuration (median is reported).",
    )
    parser.add_argument(
        "--max-config",
        type=int,
        default=6,
        choices=range(1, 7),
        help="Highest config to evaluate (default: all six; e.g. 4 to skip Ours^I and Ours^E).",
    )
    args = parser.parse_args()

    comp_summary, verdict_summary = eval_scenario(
        scenario_configs,
        max_workers=args.threads,
        timeout=args.timeout,
        repetitions=args.repetitions,
        max_config=args.max_config,
    )

    path = Path(__file__).parent / "output/planning"
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
    print("##### Overall Summary #######")
    with open(f"{path}/comp_summary.txt", "w") as f:
        f.write(tabulate(comp_summary, headers="firstrow", tablefmt="latex", floatfmt=".2f"))
    # computed and peak stored verdicts of the rule monitor per scenario and configuration (empty if the run failed)
    with open(path / "planning_verdicts.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["scenario", "config", "computed_verdicts", "stored_verdicts"])
        writer.writerows(verdict_summary)
