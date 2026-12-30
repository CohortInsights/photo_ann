import argparse
import importlib
import time
from copy import deepcopy
from pathlib import Path

import yaml


def load_yaml(
    config_path: Path
) -> dict:
    with config_path.open(
        "r",
        encoding="utf-8"
    ) as f:
        return yaml.safe_load(f) or {}


def merge_config(
    base: dict,
    override: dict
) -> dict:
    """
    Recursively merge override configuration into base configuration.

    Dictionary values are merged recursively.
    All other values, including lists, replace the base value.
    """
    result = deepcopy(
        base
    )

    for key, value in override.items():

        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = merge_config(
                result[key],
                value
            )

        else:
            result[key] = deepcopy(
                value
            )

    return result

def load_context(
    app_config_path: Path,
    run_config_path: Path
) -> dict:
    app_config = load_yaml(
        app_config_path
    )

    run_config = load_yaml(
        run_config_path
    )

    context = merge_config(
        app_config,
        run_config
    )

    run_pipeline = run_config.get(
        "pipeline",
        {}
    )

    merged_pipeline = context.get(
        "pipeline",
        {}
    )

    #
    # Include stages explicitly declared in the run
    # configuration or designated to run by default.
    #
    context["pipeline"] = {
        stage_name: stage_config
        for stage_name, stage_config
        in merged_pipeline.items()
        if (
            stage_name in run_pipeline
            or stage_config.get(
                "run_by_default",
                False
            )
        )
    }

    return context

def resolve_output(
    context: dict,
    path: str
):
    """
    Resolve a simple output path from the shared context.

    Supported forms:
        photos
        photos[].metadata.canonical
    """
    parts = path.split(".")

    def resolve(
        value,
        remaining_parts
    ):
        if not remaining_parts:
            return value

        part = remaining_parts[0]

        if part.endswith("[]"):
            key = part[:-2]
            items = value[key]

            return [
                resolve(
                    item,
                    remaining_parts[1:]
                )
                for item in items
            ]

        return resolve(
            value[part],
            remaining_parts[1:]
        )

    return resolve(
        context,
        parts
    )


def summarize_item(
    item
):
    """
    Reduce a complex output item to a concise identifier
    when possible.
    """
    if not isinstance(
        item,
        dict
    ):
        return item

    source = item.get(
        "source"
    )

    if isinstance(
        source,
        dict
    ):
        if "image_path" in source:
            return source[
                "image_path"
            ]

        if "filename" in source:
            return source[
                "filename"
            ]

    return item


def summarize_value(
    value
):
    """
    Summarize collection outputs rather than printing
    every element.
    """
    if isinstance(
        value,
        list
    ):
        summary = {
            "count": len(value)
        }

        if value:
            summary["first"] = summarize_item(
                value[0]
            )

            if len(value) > 1:
                summary["last"] = summarize_item(
                    value[-1]
                )

        return summary

    return value


def report_outputs(
    context: dict,
    outputs: list[str]
) -> None:
    print(
        "\nDeclared outputs:"
    )

    for output in outputs:
        print(
            f"\n{output}:"
        )

        try:
            value = resolve_output(
                context,
                output
            )

            summary = summarize_value(
                value
            )

            if (
                isinstance(summary, dict)
                and "count" in summary
            ):
                print(
                    f"  count: {summary['count']}"
                )

                if "first" in summary:
                    print(
                        f"  first: {summary['first']}"
                    )

                if "last" in summary:
                    print(
                        f"  last: {summary['last']}"
                    )

            else:
                print(
                    f"  {summary}"
                )

        except (
            KeyError,
            TypeError
        ):
            print(
                "  <not present>"
            )


def validate_outputs(
    context: dict,
    outputs: list[str]
) -> None:
    for output in outputs:
        try:
            resolve_output(
                context,
                output
            )

        except (
            KeyError,
            TypeError
        ) as exc:
            raise RuntimeError(
                "Pipeline stage failed to produce "
                f"declared output: {output}"
            ) from exc


def run_pipeline(
    context: dict
) -> None:
    pipeline = context.get(
        "pipeline",
        {}
    )

    for (
        stage_name,
        stage_config
    ) in pipeline.items():

        if not stage_config.get(
            "enabled",
            True
        ):
            print(
                f"Skipping pipeline stage: {stage_name}"
            )
            continue

        module_name = stage_config.get(
            "module"
        )

        if not module_name:
            raise ValueError(
                f"Pipeline stage '{stage_name}' "
                "does not define a module"
            )

        module = importlib.import_module(
            f"pipeline.{module_name}"
        )

        if not hasattr(
            module,
            "process"
        ):
            raise AttributeError(
                f"Pipeline module 'pipeline.{module_name}' "
                "does not define process(context, config)"
            )

        print(
            f"Running pipeline stage: {stage_name}"
        )

        start_time = time.perf_counter()

        module.process(
            context,
            stage_config
        )

        elapsed_time = (
                time.perf_counter()
                - start_time
        )

        print(
            f"Completed pipeline stage: "
            f"{stage_name} "
            f"({elapsed_time:.2f} seconds)"
        )

        outputs = stage_config.get(
            "outputs",
            []
        )

        validate_outputs(
            context,
            outputs
        )

        if stage_config.get(
            "report",
            False
        ):
            report_outputs(
                context,
                outputs
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Photo Ann album processing"
    )

    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Path to run-specific Photo Ann YAML configuration file",
    )

    parser.add_argument(
        "--app-config",
        type=Path,
        default=Path(
            "conf/app.yaml"
        ),
        help=(
            "Path to application configuration "
            "(default: conf/app.yaml)"
        ),
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    context = load_context(
        args.app_config,
        args.config
    )

    run_pipeline(
        context
    )


if __name__ == "__main__":
    main()