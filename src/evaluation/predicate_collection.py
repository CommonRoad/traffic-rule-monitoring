import itertools
import re
from typing import Dict, List

import crmonitor

# values of the quantified variables in the traffic rules; intersections are taken from the scenario (None)
variable_domains: Dict[str, List[str] | None] = {
    "d": ["left", "right", "straight"],
    "dir": ["left", "right", "straight"],
    "dir1": ["left", "right", "straight"],
    "dir2": ["left", "right", "straight"],
    "i1": None,
}

# arguments which are passed to the predicates as vehicles
vehicle_arguments = {"'x_ego'", "x_o", "x_p"}


def extract_arg_combinations(pred_name: str, rules: List[str]) -> List[List[str | None]]:
    """
    Extracts the argument combinations (without vehicles) with which a predicate occurs in the given traffic rules, so
    that costs and satisfaction probabilities correspond to the evaluation of these rules. Named parameters are replaced
    by their values and quantified variables by all values of their domain.

    :param pred_name: Name of the predicate (with suffix _predicate).
    :param rules: IDs of the traffic rules.
    :return: Argument combinations; None is a placeholder for the ID of an intersection (see insert_intersection_ids).
    """
    parameters = crmonitor.get_rule_parameters()
    combinations = set()
    for rule_id, formula, *_ in crmonitor.get_traffic_rules_complete():
        if rule_id not in rules:
            continue
        for call in re.findall(rf"(?<!\w){pred_name.removesuffix('_predicate')}\(([^()]*)\)", formula):
            values = []
            for arg in (arg.strip() for arg in call.split(",")):
                if arg in vehicle_arguments:
                    continue
                if arg.startswith("'"):
                    name = arg.strip("'")
                    values.append([str(parameters[name]) if name in parameters else name])
                else:
                    values.append(variable_domains[arg] or [None])
            combinations.update(itertools.product(*values))
    # some predicates without arguments still access the first argument
    return [list(comb) or ["0.0"] for comb in sorted(combinations, key=str)]


def insert_intersection_ids(arguments: List[str | None], intersection_ids: List[int]) -> List[List[str]]:
    """Replaces the placeholder of an intersection by each intersection of a scenario."""
    if None not in arguments:
        return [arguments]
    return [[str(inter_id) if arg is None else arg for arg in arguments] for inter_id in intersection_ids]
