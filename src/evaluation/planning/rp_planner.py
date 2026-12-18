import logging
import statistics
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Collection, List, Tuple

from commonroad.visualization.mp_renderer import MPRenderer
from commonroad_rp.feedback import RejectedCandidate
from commonroad_rp.high_level_planner import HighLevelPlanner
from commonroad_rp.reactive_planner import ReactivePlanner
from commonroad_rp.utility.config import ReactivePlannerConfiguration
from commonroad_rp.utility.evaluation import (
    create_full_solution_ego_vehicle,
    evaluate_results,
)
from commonroad_rp.utility.logger import initialize_logger
from commonroad_rp.utility.utils_coordinate_system import (
    CoordinateSystem,
    create_coordinate_system,
    create_initial_ref_path,
)
from commonroad_rp.utility.visualization import plot_final_trajectory, visualize_planner_at_timestep

from evaluation.common.scenario_eval import create_ego_draw_params

logger = logging.getLogger(__name__)


@dataclass
class PlanningResult:
    """Result of a closed-loop planning run."""

    # median computation time of the rule checks per planning cycle
    median_comp_time: float = 0.0
    # True if the goal was reached, False if planning stopped because no rule-compliant trajectory was found
    goal_reached: bool = True
    # feedback F of the planning cycle in which no rule-compliant trajectory was found (Alg. 1 returns F instead of a
    # trajectory); the calling application has to execute a fail-safe trajectory or repair the trajectory using F
    feedback: List[RejectedCandidate] = field(default_factory=list)
    # time step in which no rule-compliant trajectory was found
    failure_time_step: int | None = None
    # verdicts computed by the rule monitor over all planning cycles and the sum over the rules of the peak number of
    # stored verdicts (None without rule monitoring)
    num_evaluations: int | None = None
    num_stored_verdicts: int | None = None


def _create_high_level_planner(config: ReactivePlannerConfiguration) -> HighLevelPlanner:
    """Creates the high-level planner (adapts the lateral and longitudinal sampling space, e.g., for stopping)."""
    # the high-level planner starts visualization worker processes, which are not needed since we draw ourselves
    config.debug.num_workers_viz = 0
    hlp = HighLevelPlanner(config)
    hlp.visualize = lambda timestep: None
    return hlp


def plan_first_step(config: ReactivePlannerConfiguration) -> Tuple[ReactivePlanner, tuple | None]:
    """
    Plans the first planning cycle of the scenario (used for the set-based evaluation) and applies the first state of
    the planned trajectory, i.e., the planner is reset to the second state as in the closed-loop run.
    The high-level planner is used if config.planning.high_level_planner is set.

    :return: planner and optimal trajectory (None if no rule-compliant trajectory exists, see planner.feedback)
    """
    if config.planning.high_level_planner:
        hlp = _create_high_level_planner(config)
        found = hlp.plan_new_trajectory(0)  # records the first state and resets the planner
        return hlp.planner, hlp.optimal_traj if found else None

    ref_path_orig = create_initial_ref_path(config.scenario.lanelet_network, config.planning_problem)
    planner = ReactivePlanner(config)
    planner.set_reference_path(coordinate_system=create_coordinate_system(ref_path_orig))
    planner.record_state_and_input(planner.x_0)
    planner.set_desired_velocity(current_speed=planner.x_0.velocity)
    optimal = planner.plan()
    if optimal is not None:
        planner.record_state_and_input(optimal[0].state_list[1])
        planner.reset(
            initial_state_cart=planner.record_state_list[-1],
            initial_state_curv=(optimal[1][1], optimal[2][1]),
            collision_checker=planner.collision_checker,
            coordinate_system=planner.coordinate_system,
        )
    return planner, optimal


def _log_feedback(time_step: int, feedback: List[RejectedCandidate]):
    violated = Counter(rule for candidate in feedback for rule in candidate.violated_rules)
    logger.warning(
        f"No rule-compliant trajectory found at time step {time_step}: {len(feedback)} candidates rejected, "
        f"violated rules (number of candidates): {dict(violated)}. A fail-safe trajectory has to be executed."
    )


def _draw_time_step(config, planner, ego_vehicle, sampled_trajectory_bundle, current_count, plot_limits):
    rnd = MPRenderer(figsize=(20, 10))
    rnd.draw_params.axis_visible = False
    rnd.draw_params.dynamic_obstacle.vehicle_shape.occupancy.shape.edgecolor = "black"
    visualize_planner_at_timestep(
        scenario=config.scenario,
        planning_problem=config.planning_problem,
        ego=ego_vehicle,
        traj_set=sampled_trajectory_bundle,
        ref_path=planner.reference_path,
        timestep=current_count,
        config=config,
        rnd=rnd,
        ego_params=create_ego_draw_params(current_count),
        plot_limits=plot_limits,
    )


class NoRuleCompliantTrajectoryError(RuntimeError):
    """Planning stopped since no rule-compliant trajectory exists; the result holds the feedback F."""

    def __init__(self, result: PlanningResult):
        super().__init__(f"No rule-compliant trajectory found at time step {result.failure_time_step}.")
        self.result = result


def run_planner_cr_scenario(
    config: ReactivePlannerConfiguration,
    plot_limits: Tuple[float, float, float, float] | None = None,
    vis_time_steps: Collection[int] | None = None,
) -> float:
    """
    Runs the planner and returns the median computation time of the rule checks (see plan_cr_scenario).

    :raises NoRuleCompliantTrajectoryError: if the goal was not reached since no rule-compliant trajectory was found;
        the computation time of such a run is not comparable, so callers report it as a failed run.
    """
    return run_planner_cr_scenario_result(config, plot_limits, vis_time_steps).median_comp_time


def run_planner_cr_scenario_result(
    config: ReactivePlannerConfiguration,
    plot_limits: Tuple[float, float, float, float] | None = None,
    vis_time_steps: Collection[int] | None = None,
) -> PlanningResult:
    """
    Runs the planner and returns the result of a run that reached the goal (computation time and verdict statistics).

    :raises NoRuleCompliantTrajectoryError: if the goal was not reached since no rule-compliant trajectory was found.
    """
    result = plan_cr_scenario(config, plot_limits, vis_time_steps)
    if not result.goal_reached:
        raise NoRuleCompliantTrajectoryError(result)
    return result


def plan_cr_scenario(
    config: ReactivePlannerConfiguration,
    plot_limits: Tuple[float, float, float, float] | None = None,
    vis_time_steps: Collection[int] | None = None,
) -> PlanningResult:
    """
    Closed-loop planning in a CommonRoad scenario as in Alg. 1 (rule-compliant motion planning).

    If no rule-compliant trajectory is found in a planning cycle, the planner returns the feedback F instead of a
    trajectory (Alg. 1, last line). The run then stops and F is returned in the result such that the caller can
    execute a fail-safe trajectory or repair the trajectory.
    If config.planning.high_level_planner is set, the high-level planner adapts the sampling space.

    :param vis_time_steps: time steps to visualize (None: all). In all other time steps, the complete collision and rule
        evaluation of all candidates is switched off since it is only needed to color the candidates; the planned
        trajectory is the same (first valid candidate in the order of the costs).
    """
    initialize_logger(config)
    complete_collision_eval = config.debug.complete_collision_eval
    complete_rule_eval = config.debug.complete_rule_eval
    save_or_show = config.debug.show_plots or config.debug.save_plots
    use_hlp = config.planning.high_level_planner
    if use_hlp:
        # we draw the planning steps ourselves (plot limits, ego style) as for the plain planner
        hlp = _create_high_level_planner(config)
        planner = hlp.planner
    else:
        ref_path_orig = create_initial_ref_path(config.scenario.lanelet_network, config.planning_problem)
        rp_cosys: CoordinateSystem = create_coordinate_system(ref_path_orig)
        planner = ReactivePlanner(config)
        planner.set_reference_path(coordinate_system=rp_cosys)
        planner.record_state_and_input(planner.x_0)

    result = PlanningResult()
    comp_times = []

    # Run Planning
    optimal = None
    while not planner.goal_reached():
        current_count = len(planner.record_state_list) - 1
        ego_vehicle = None
        sampled_trajectory_bundle = None

        visualize = save_or_show and (vis_time_steps is None or current_count in vis_time_steps)
        if vis_time_steps is not None:
            config.debug.complete_collision_eval = complete_collision_eval and visualize
            config.debug.complete_rule_eval = complete_rule_eval and visualize

        # check if planning cycle or not
        plan_new_trajectory = current_count % config.planning.replanning_frequency == 0
        if plan_new_trajectory:
            # new planning cycle -> plan a new optimal trajectory
            if use_hlp:
                # the high-level planner sets the desired velocity and the sampling space, plans, and resets the planner
                found = hlp.plan_new_trajectory(current_count)
                optimal = hlp.optimal_traj if found else None
            else:
                planner.set_desired_velocity(current_speed=planner.x_0.velocity)
                optimal = planner.plan()

            # feedback F of this planning cycle (needed if planning fails, then the planner has not been reset)
            feedback = list(planner.feedback)

            if not optimal:
                # Alg. 1 returns F instead of a trajectory
                _log_feedback(current_count, feedback)
                result.goal_reached = False
                result.feedback = feedback
                result.failure_time_step = current_count
                break

            comp_times.append(planner.journal["rule_check"])
            if not use_hlp:
                # record state and input
                planner.record_state_and_input(optimal[0].state_list[1])

                # reset planner state for re-planning
                planner.reset(
                    initial_state_cart=planner.record_state_list[-1],
                    initial_state_curv=(optimal[1][1], optimal[2][1]),
                    collision_checker=planner.collision_checker,
                    coordinate_system=planner.coordinate_system,
                )

            # visualization: create ego Vehicle for planned trajectory and store sampled trajectory set
            if visualize:
                ego_vehicle = planner.convert_state_list_to_commonroad_object(optimal[0].state_list)
                if config.debug.draw_traj_set:
                    sampled_trajectory_bundle = deepcopy(planner.stored_trajectories)
        else:
            # continue on optimal trajectory
            temp = current_count % config.planning.replanning_frequency

            # record state and input and reset planner state for re-planning
            if use_hlp:
                hlp.simulate_step(current_count)
            else:
                planner.record_state_and_input(optimal[0].state_list[1 + temp])
                planner.reset(
                    initial_state_cart=planner.record_state_list[-1],
                    initial_state_curv=(optimal[1][1 + temp], optimal[2][1 + temp]),
                    collision_checker=planner.collision_checker,
                    coordinate_system=planner.coordinate_system,
                )
            if visualize:
                ego_vehicle = planner.convert_state_list_to_commonroad_object(optimal[0].state_list)

        print(f"current time step: {current_count}")

        # visualize the current time step of the simulation
        if visualize:
            _draw_time_step(config, planner, ego_vehicle, sampled_trajectory_bundle, current_count, plot_limits)
        if config.monitor.with_rule_monitoring:
            planner.prepare_monitor()

    config.debug.complete_collision_eval = complete_collision_eval
    config.debug.complete_rule_eval = complete_rule_eval

    if config.monitor.with_rule_monitoring and config.rule_monitor is not None:
        result.num_evaluations = config.rule_monitor.get_num_evaluations()
        result.num_stored_verdicts = config.rule_monitor.get_num_stored_verdicts()

    if comp_times:
        cleaned_times = [comp_times[0]]
        for idx in range(len(comp_times) - 1):
            cleaned_times.append(comp_times[idx + 1] - comp_times[idx])
        result.median_comp_time = statistics.median(cleaned_times)

    if (config.debug.save_plots or config.debug.show_plots) and len(planner.record_state_list) > 1:
        ego_vehicle_solution = create_full_solution_ego_vehicle(config, planner.record_state_list)
        rnd = MPRenderer(figsize=(20, 10))
        rnd.draw_params.axis_visible = False
        rnd.draw_params.dynamic_obstacle.vehicle_shape.occupancy.shape.edgecolor = "black"
        plot_final_trajectory(
            config.scenario,
            config.planning_problem,
            ego_vehicle_solution.prediction.trajectory.state_list,
            config,
            ego_vehicle=ego_vehicle_solution,
            rnd=rnd,
            ego_params=create_ego_draw_params(0),
            plot_limits=plot_limits,
        )
        evaluate_results(config, ego_vehicle_solution.prediction.trajectory, planner.record_input_list)

    return result
