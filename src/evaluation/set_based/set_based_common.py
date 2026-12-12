from copy import deepcopy
from typing import List, Union

from commonroad.common.common_scenario import ScenarioID
from commonroad.visualization.mp_renderer import MPRenderer
from commonroad_rp.utility.config import ReactivePlannerConfiguration
from commonroad_rp.utility.visualization import visualize_planner_at_timestep

from evaluation.common.scenario_eval import create_ego_draw_params
from evaluation.planning.rp_planner import plan_first_step
from evaluation.set_based.set_based_vis import draw_figure


def execute_rp(rp_config: ReactivePlannerConfiguration, pl: List[Union[int, float]], left_turn: bool):
    # plan the first cycle with the high-level planner as in the closed-loop evaluation (evaluation.tex:21)
    rp_config.planning.high_level_planner = True
    planner, optimal = plan_first_step(rp_config)
    if optimal is None:
        raise RuntimeError(f"No rule-compliant trajectory found, rejected candidates: {len(planner.feedback)}")

    if rp_config.debug.show_plots or rp_config.debug.save_plots:
        ego_vehicle = planner.convert_state_list_to_commonroad_object(optimal[0].state_list)
        sampled_trajectory_bundle = None
        if rp_config.debug.draw_traj_set:
            sampled_trajectory_bundle = deepcopy(planner.stored_trajectories)
    current_count = 0

    if left_turn:
        draw_figure(
            scenario=rp_config.scenario,
            planning_problem=rp_config.planning_problem,
            ego=ego_vehicle,
            traj_set=sampled_trajectory_bundle,
            ref_path=planner.reference_path,
            timestep=current_count,
            config=rp_config,
            plot_limits=pl,
        )
    else:
        rnd = MPRenderer(figsize=(20, 10), plot_limits=pl)
        rnd.draw_params.axis_visible = False
        visualize_planner_at_timestep(
            scenario=rp_config.scenario,
            planning_problem=rp_config.planning_problem,
            ego=ego_vehicle,
            traj_set=sampled_trajectory_bundle,
            ref_path=planner.reference_path,
            timestep=current_count,
            config=rp_config,
            plot_limits=pl,
            ego_params=create_ego_draw_params(current_count),
            rnd=rnd,
        )


def set_scenario_id(rp_config):
    sc_id = ScenarioID(
        country_id=rp_config.scenario.scenario_id.country_id,
        map_name=rp_config.scenario.scenario_id.map_name + "_no_monitor",
        map_id=rp_config.scenario.scenario_id.map_id,
        configuration_id=rp_config.scenario.scenario_id.configuration_id,
        obstacle_behavior=rp_config.scenario.scenario_id.obstacle_behavior,
        prediction_id=rp_config.scenario.scenario_id.prediction_id,
    )
    return sc_id
