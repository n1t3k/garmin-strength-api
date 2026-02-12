#!/usr/bin/env python3
"""
Garmin Strength Workout Builder CLI

Generate valid Garmin Connect workout JSON from simple YAML/CLI input.

Usage:
    python workout_builder.py --name "My Workout" --exercise "GOBLET_SQUAT:3x10:6kg" --exercise "PLANK:3x60s"
    python workout_builder.py --from-yaml workout.yaml --output workout.json
    
Examples:
    # Simple workout from CLI
    python workout_builder.py \
        --name "Quick Home Workout" \
        --exercise "PUSH_UP:3x15" \
        --exercise "GOBLET_SQUAT:4x10:8kg" \
        --exercise "PLANK:3x45s" \
        --rest 60

    # From YAML file
    python workout_builder.py --from-yaml my_workout.yaml
"""

import argparse
import json
import re
import sys
from typing import Optional
import uuid


# Exercise category mapping (most common exercises)
EXERCISE_CATEGORIES = {
    # Squats
    "GOBLET_SQUAT": "SQUAT",
    "BARBELL_BACK_SQUAT": "SQUAT",
    "BARBELL_FRONT_SQUAT": "SQUAT",
    "PISTOL_SQUAT": "SQUAT",
    "SPLIT_SQUAT": "SQUAT",
    "BULGARIAN_SPLIT_SQUAT": "SQUAT",
    
    # Deadlifts
    "BARBELL_DEADLIFT": "DEADLIFT",
    "ROMANIAN_DEADLIFT": "DEADLIFT",
    "SINGLE_LEG_ROMANIAN_DEADLIFT": "DEADLIFT",
    "SUMO_DEADLIFT": "DEADLIFT",
    
    # Bench Press
    "BARBELL_BENCH_PRESS": "BENCH_PRESS",
    "DUMBBELL_BENCH_PRESS": "BENCH_PRESS",
    "INCLINE_DUMBBELL_BENCH_PRESS": "BENCH_PRESS",
    "CLOSE_GRIP_BARBELL_BENCH_PRESS": "BENCH_PRESS",
    
    # Push-ups
    "PUSH_UP": "PUSH_UP",
    "DIAMOND_PUSH_UP": "PUSH_UP",
    "WIDE_HANDS_PUSH_UP": "PUSH_UP",
    "DECLINE_PUSH_UP": "PUSH_UP",
    "PIKE_PUSH_UP": "PUSH_UP",
    
    # Pull-ups
    "PULL_UP": "PULL_UP",
    "CHIN_UP": "PULL_UP",
    "BAND_ASSISTED_CHIN_UP": "PULL_UP",
    
    # Rows
    "ONE_ARM_BENT_OVER_ROW": "ROW",
    "BARBELL_BENT_OVER_ROW": "ROW",
    "BAND_PULL_APART": "ROW",
    "INVERTED_ROW": "ROW",
    
    # Planks
    "PLANK": "PLANK",
    "SIDE_PLANK": "PLANK",
    "PLANK_WITH_ARM_RAISE": "PLANK",
    "PLANK_WITH_LEG_RAISE": "PLANK",
    
    # Lunges
    "FORWARD_LUNGE": "LUNGE",
    "REVERSE_LUNGE": "LUNGE",
    "WALKING_LUNGE": "LUNGE",
    "LATERAL_LUNGE": "LUNGE",
    
    # Hip raises
    "HIP_RAISE": "HIP_RAISE",
    "KETTLEBELL_SWING": "HIP_RAISE",
    "BARBELL_HIP_THRUST": "HIP_RAISE",
    "GLUTE_BRIDGE": "HIP_RAISE",
    
    # Shoulder press
    "DUMBBELL_SHOULDER_PRESS": "SHOULDER_PRESS",
    "BARBELL_OVERHEAD_PRESS": "SHOULDER_PRESS",
    "ARNOLD_PRESS": "SHOULDER_PRESS",
    
    # Curls
    "STANDING_DUMBBELL_BICEPS_CURL": "CURL",
    "HAMMER_CURL": "CURL",
    "BARBELL_CURL": "CURL",
    
    # Triceps
    "OVERHEAD_TRICEPS_EXTENSION": "TRICEPS_EXTENSION",
    "DUMBBELL_KICKBACK": "TRICEPS_EXTENSION",
    "TRICEPS_DIP": "TRICEPS_EXTENSION",
    
    # Leg raises
    "LYING_STRAIGHT_LEG_RAISE": "LEG_RAISE",
    "HANGING_LEG_RAISE": "LEG_RAISE",
    
    # Calf raises
    "STANDING_CALF_RAISE": "CALF_RAISE",
    "SINGLE_LEG_STANDING_CALF_RAISE": "CALF_RAISE",
}


def get_category(exercise_name: str) -> str:
    """Get the category for an exercise, with fallback."""
    return EXERCISE_CATEGORIES.get(exercise_name, "UNKNOWN")


def parse_exercise_spec(spec: str) -> dict:
    """
    Parse exercise specification string.
    
    Formats:
        EXERCISE_NAME:SETSxREPS           -> 3x10 reps
        EXERCISE_NAME:SETSxTIMEs          -> 3x60s (time-based)
        EXERCISE_NAME:SETSxREPS:WEIGHTkg  -> 3x10 with 6kg weight
    
    Examples:
        "GOBLET_SQUAT:3x10:6kg"
        "PLANK:3x60s"
        "PUSH_UP:4x15"
    """
    parts = spec.split(":")
    
    if len(parts) < 2:
        raise ValueError(f"Invalid exercise spec: {spec}. Expected format: EXERCISE:SETSxREPS[:WEIGHTkg]")
    
    exercise_name = parts[0].upper()
    sets_reps = parts[1]
    weight = None
    
    if len(parts) >= 3:
        weight_match = re.match(r"(\d+(?:\.\d+)?)\s*kg", parts[2], re.IGNORECASE)
        if weight_match:
            weight = float(weight_match.group(1))
    
    # Parse sets x reps/time
    match = re.match(r"(\d+)x(\d+)(s)?", sets_reps)
    if not match:
        raise ValueError(f"Invalid sets/reps format: {sets_reps}. Expected: SETSxREPS or SETSxTIMEs")
    
    sets = int(match.group(1))
    value = int(match.group(2))
    is_time_based = match.group(3) == "s"
    
    return {
        "exercise_name": exercise_name,
        "category": get_category(exercise_name),
        "sets": sets,
        "reps": None if is_time_based else value,
        "duration_seconds": value if is_time_based else None,
        "weight_kg": weight,
    }


def build_exercise_step(exercise: dict, step_order: int) -> dict:
    """Build an ExecutableStepDTO for an exercise."""
    step = {
        "type": "ExecutableStepDTO",
        "stepOrder": step_order,
        "stepType": {"stepTypeId": 3, "stepTypeKey": "interval", "displayOrder": 3},
        "targetType": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target", "displayOrder": 1},
        "category": exercise["category"],
        "exerciseName": exercise["exercise_name"],
    }
    
    if exercise["duration_seconds"]:
        # Time-based (e.g., planks)
        step["endCondition"] = {
            "conditionTypeId": 2,
            "conditionTypeKey": "time",
            "displayOrder": 2,
            "displayable": True,
        }
        step["endConditionValue"] = float(exercise["duration_seconds"])
    else:
        # Rep-based
        step["endCondition"] = {
            "conditionTypeId": 10,
            "conditionTypeKey": "reps",
            "displayOrder": 10,
            "displayable": True,
        }
        step["endConditionValue"] = float(exercise["reps"])
    
    if exercise["weight_kg"]:
        step["weightValue"] = exercise["weight_kg"]
        step["weightUnit"] = {"unitId": 8, "unitKey": "kilogram", "factor": 1000.0}
    
    return step


def build_rest_step(step_order: int, duration_seconds: int = 60) -> dict:
    """Build an ExecutableStepDTO for rest."""
    return {
        "type": "ExecutableStepDTO",
        "stepOrder": step_order,
        "stepType": {"stepTypeId": 5, "stepTypeKey": "rest", "displayOrder": 5},
        "endCondition": {
            "conditionTypeId": 2,
            "conditionTypeKey": "time",
            "displayOrder": 2,
            "displayable": True,
        },
        "endConditionValue": float(duration_seconds),
        "targetType": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target", "displayOrder": 1},
    }


def build_repeat_group(exercise: dict, step_order: int, rest_seconds: int = 60) -> dict:
    """Build a RepeatGroupDTO for an exercise with sets and rest."""
    inner_step_order = step_order + 1
    
    inner_steps = [
        build_exercise_step(exercise, inner_step_order),
        build_rest_step(inner_step_order + 1, rest_seconds),
    ]
    
    return {
        "type": "RepeatGroupDTO",
        "stepOrder": step_order,
        "stepType": {"stepTypeId": 6, "stepTypeKey": "repeat", "displayOrder": 6},
        "numberOfIterations": exercise["sets"],
        "endCondition": {
            "conditionTypeId": 7,
            "conditionTypeKey": "iterations",
            "displayOrder": 7,
            "displayable": False,
        },
        "endConditionValue": float(exercise["sets"]),
        "skipLastRestStep": True,
        "smartRepeat": False,
        "workoutSteps": inner_steps,
    }


def build_workout(name: str, exercises: list[dict], rest_seconds: int = 60, description: str = "") -> dict:
    """Build complete workout JSON."""
    workout_steps = []
    step_order = 1
    
    for exercise in exercises:
        group = build_repeat_group(exercise, step_order, rest_seconds)
        workout_steps.append(group)
        # Each RepeatGroupDTO with 2 inner steps takes 3 step orders
        step_order += 3
    
    return {
        "sportType": {
            "sportTypeId": 5,
            "sportTypeKey": "strength_training",
            "displayOrder": 5,
        },
        "workoutName": name,
        "description": description or f"Generated by Garmin Workout Builder",
        "workoutSegments": [
            {
                "segmentOrder": 1,
                "sportType": {
                    "sportTypeId": 5,
                    "sportTypeKey": "strength_training",
                    "displayOrder": 5,
                },
                "workoutSteps": workout_steps,
            }
        ],
    }


def main():
    parser = argparse.ArgumentParser(
        description="Generate Garmin Connect strength workout JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --name "Home Workout" --exercise "PUSH_UP:3x15" --exercise "PLANK:3x60s"
  %(prog)s --name "Leg Day" --exercise "GOBLET_SQUAT:4x10:8kg" --exercise "FORWARD_LUNGE:3x12" --rest 90
        """,
    )
    
    parser.add_argument("--name", "-n", required=True, help="Workout name")
    parser.add_argument(
        "--exercise", "-e", 
        action="append", 
        required=True,
        help="Exercise spec: EXERCISE_NAME:SETSxREPS[:WEIGHTkg] (can be repeated)"
    )
    parser.add_argument("--rest", "-r", type=int, default=60, help="Rest between sets in seconds (default: 60)")
    parser.add_argument("--description", "-d", default="", help="Workout description")
    parser.add_argument("--output", "-o", help="Output file (default: stdout)")
    parser.add_argument("--compact", action="store_true", help="Compact JSON output")
    
    args = parser.parse_args()
    
    # Parse exercises
    exercises = []
    for spec in args.exercise:
        try:
            exercise = parse_exercise_spec(spec)
            exercises.append(exercise)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
    
    # Build workout
    workout = build_workout(
        name=args.name,
        exercises=exercises,
        rest_seconds=args.rest,
        description=args.description,
    )
    
    # Output
    indent = None if args.compact else 2
    json_output = json.dumps(workout, indent=indent)
    
    if args.output:
        with open(args.output, "w") as f:
            f.write(json_output)
        print(f"Workout saved to {args.output}", file=sys.stderr)
    else:
        print(json_output)


if __name__ == "__main__":
    main()
