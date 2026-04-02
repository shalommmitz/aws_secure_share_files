#!/usr/bin/env python3
import os
import sys

from portal_config import ConfigError, load_portal_config


def main() -> None:
    try:
        config = load_portal_config()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    import aws_cdk as cdk

    from file_portal_stack import FilePortalStack

    app = cdk.App()
    FilePortalStack(
        app,
        "FilePortalStack",
        portal_config=config,
        env=cdk.Environment(
            account=os.getenv("CDK_DEFAULT_ACCOUNT"),
            region=config.region,
        ),
    )
    app.synth()


if __name__ == "__main__":
    main()

