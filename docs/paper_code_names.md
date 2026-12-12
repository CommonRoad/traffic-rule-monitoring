# Paper and Code Names of Rules and Predicates

The paper (traffic rules section and set-based planning section) uses shortened names for rules and predicates.
The tables list the paper name and the corresponding name in the code of the CommonRoad tools used by this evaluation.
Paths refer to [commonroad-monitor](https://github.com/CommonRoad/commonroad-monitor) (rule IDs in
[`include/crmonitor_cpp/monitor/rules/`](https://github.com/CommonRoad/commonroad-monitor/tree/develop/include/crmonitor_cpp/monitor/rules), meta predicates in [`src/crmonitor_cpp/monitor/meta_predicate.cpp`](https://github.com/CommonRoad/commonroad-monitor/blob/develop/src/crmonitor_cpp/monitor/meta_predicate.cpp)) unless the
[environment model](https://github.com/CommonRoad/environment-model) is named. Names that are not listed are identical in paper and code. Paper names without a counterpart
are marked explicitly. The names of the monitor configurations are listed in the [README](../README.md) (section "Monitor Configurations").

### Rules
| Paper                         | Code      | Remark                                                                                      |
|-------------------------------|-----------|---------------------------------------------------------------------------------------------|
| R-G1 ... R-G4                 | R_G1 ... R_G4 | safe distance, unnecessary braking, speed limit, traffic flow                           |
| R-IN1 ... R-IN5               | R_U1 ... R_U5 | stop line (stop sign), traffic light, right before left, priority, turning left; the paper prefix IN (intersection) is U (urban) in the code |
| R-I1 ... R-I5                 | R_I1 ... R_I5 | stopping, driving faster than left traffic, no reversing and turning, emergency lane (`R_I4`, "rescue lane"), entering vehicles |
| R-G1 with set-based cut-in    | R_GS1     | set-based version of R_G1 ([`set_based_rules.h`](https://github.com/CommonRoad/commonroad-monitor/blob/develop/include/crmonitor_cpp/monitor/rules/set_based_rules.h)); uses `set_based_cutin` and the `_must`/`_may` predicate versions |
| R-IN5 (set-based)             | R_US5     | set-based version of R_U5 ([`set_based_rules.h`](https://github.com/CommonRoad/commonroad-monitor/blob/develop/include/crmonitor_cpp/monitor/rules/set_based_rules.h)); uses the `_must`/`_may` predicate versions |
| (not in the paper)            | R_G5 ... R_G14, R_I6, R_I7, R_U6 ... R_U12 | additional rules of commonroad-monitor, see [`docs/implemented_rules.md`](https://github.com/CommonRoad/commonroad-monitor/blob/develop/docs/implemented_rules.md) |

### Predicates
| Paper                                  | Code                                         | Remark                                                                 |
|----------------------------------------|----------------------------------------------|------------------------------------------------------------------------|
| `keeps_safe_distance`                  | `keeps_safe_distance_prec`                   | first argument is the follower, second argument the leader             |
| `slightly_higher_speed`                | `drives_with_slightly_higher_speed`          |                                                                        |
| `at_traffic_light`                     | `relevant_traffic_light`                     | the rules use `relevant_traffic_light`; the code also has a different predicate `at_traffic_light(x, direction, state)` |
| `on_dir_lanelet_with_type`             | `on_similar_oriented_lanelet_with_type`      |                                                                        |
| `parallel_to_lane_marking_of_type(x, side, type)` | `parallel_to_lane_marking_of_type_on_side(x, side', type)` | side convention differs: in the paper, `side` is the side of x on which the marking lies; in the code, `side'` is the side of the marking on which x lies (opposite). The paper's R-I2 `(ego, left, broad)`/`(o, right, broad)` is the code's `('x_ego', 'right', 'broad')`/`(x_o, 'left', 'broad')` |
| `in_front_of(k, p)` | `in_front_of(k, p)` | same order: holds if p is ahead of k, in the frame of k's reference path |
| `in_same_lane`, `in_single_lane`, `left_of`, `right_of`, `orientation_towards`, `drives_faster`, `on_incoming_left_of`, `on_lanelet_with_type`, `velocity_below_threshold`, `lane_based_orientation_similar` | same name | `lane_based_orientation_similar`: the environment model takes the arguments in the opposite order of some meta predicates, see the comment in [`meta_predicate.cpp`](https://github.com/CommonRoad/commonroad-monitor/blob/develop/src/crmonitor_cpp/monitor/meta_predicate.cpp) |
| `is_same_lane`, `adjacent_lanes`       | same name                                    | evaluated inside the monitor ([`traffic_rule_monitor.cpp`](https://github.com/CommonRoad/commonroad-monitor/blob/develop/src/crmonitor_cpp/monitor/traffic_rule_monitor.cpp)) on lane variables, only needed for the set-based cut-in |

### Meta predicates
| Paper                                                                                 | Code                                    | Remark                                                                                       |
|---------------------------------------------------------------------------------------|-----------------------------------------|----------------------------------------------------------------------------------------------|
| `succeeds(k, p)` | `succeeds(k, p)` | same order: k follows p (p is ahead of k); the paper's R-G1 `succeeds(ego, o)` is `succeeds('x_ego', x_o)` in R_G1 |
| `cut_in(k, p)`                                                                        | `cut_in(x_k, x_p)`                      | same order; the set-based definition (paper, set-based planning section) is `set_based_cutin(x_k, x_p)` |
| `in_congestion`, `in_slow_moving_traffic`, `in_queue_of_vehicles`                     | same name                               | counting quantifier over `DALL2`; paper `n_con` = `numVehCongestion` (`numVehSlowMovingTraffic`, `numVehQueueOfVehicles`), paper `v_con` = `max_congestion_velocity` |
| `turning(k, d, i)`                                                                    | `turning(x_k, dir, abc)`                | `abc` is the intersection variable (domain `DINT`)                                           |
| `same_priority(k, p, d1, d2)`, `not_endanger_intersection(k, p)`                      | same name                               |                                                                                              |

### Functions, parameters, and domains
| Paper                                    | Code                                                         | Remark                                                                |
|------------------------------------------|--------------------------------------------------------------|-----------------------------------------------------------------------|
| `front`, `rear`                          | `Obstacle::frontS`, `Obstacle::rearS` ([environment model](https://github.com/CommonRoad/environment-model))    | longitudinal position in the curvilinear coordinate system; not usable in the rule language |
| `lanelets`, `occ`                        | no rule-language counterpart                                 | internal functions of the environment model (occupied lanelets, occupancy) |
| `lane`, `lanes` (set-based cut-in)       | domains `occupied_lanes1` ... `occupied_lanes4`              | quantification `E l1 in occupied_lanes1(x_k)`, see `set_based_cutin` |
| `V_{not ego}` (quantifier domain)        | `DALL` (`DALL2` for a second obstacle variable)              | `DALLPROJ`, `DALLPROJ2` restrict to obstacles inside the projection domain |
| `I` (intersections), `BD` (directions)   | `DINT`; direction strings `'left'`, `'straight'`, `'right'`  |                                                                       |
| `t_c`, `t_c^s`                           | `tClear`, `tCutInSetBased`                                   | time parameters ([`rule_parameter.cpp`](https://github.com/CommonRoad/commonroad-monitor/blob/develop/src/crmonitor_cpp/monitor/rule_parameter.cpp))                                |

### Set-based predicate versions
The paper writes set-based rules with the same predicate names. In the code, the version is part of the name:
`<predicate>_must` (under-approximation, used for positive occurrences) and `<predicate>_may` (over-approximation, used for
negative occurrences). Available versions:

| Predicate                                                               | `_must` | `_may` |
|-------------------------------------------------------------------------|:-------:|:------:|
| `keeps_safe_distance_prec`, `in_front_of`, `in_same_lane`, `in_single_lane`, `lane_based_orientation_similar`, `in_intersection_conflict_area`, `causes_braking_intersection` | yes | yes |
| `has_priority`                                                          | yes     | no     |
| `on_oncoming_of`, `on_same_road`                                        | no      | yes    |
