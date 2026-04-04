from __future__ import annotations

import base64
import json
import shlex
from pathlib import Path

from aws_cdk import CfnOutput, RemovalPolicy, Stack
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_s3 as s3
from constructs import Construct

from portal_config import PortalConfig


GENERATE_INDEX_SCRIPT_PATH = Path(__file__).resolve().with_name("generate_index.sh")


class FilePortalStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        portal_config: PortalConfig,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        bucket = s3.Bucket(
            self,
            "FileBucket",
            bucket_name=portal_config.bucket_name,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            versioned=False,
            removal_policy=RemovalPolicy.RETAIN,
        )

        auth_function = cloudfront.Function(
            self,
            "BasicAuthFunction",
            code=cloudfront.FunctionCode.from_inline(
                _build_basic_auth_function_code(
                    portal_config.username,
                    portal_config.password,
                )
            ),
            runtime=cloudfront.FunctionRuntime.JS_2_0,
        )

        distribution = cloudfront.Distribution(
            self,
            "FileDistribution",
            default_root_object="index.html",
            minimum_protocol_version=cloudfront.SecurityPolicyProtocol.TLS_V1_2_2021,
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(bucket),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_GET_HEAD,
                cached_methods=cloudfront.CachedMethods.CACHE_GET_HEAD,
                compress=True,
                function_associations=[
                    cloudfront.FunctionAssociation(
                        event_type=cloudfront.FunctionEventType.VIEWER_REQUEST,
                        function=auth_function,
                    )
                ],
            ),
        )

        CfnOutput(self, "BucketName", value=bucket.bucket_name)
        CfnOutput(self, "DistributionId", value=distribution.distribution_id)
        CfnOutput(self, "DistributionDomainName", value=distribution.distribution_domain_name)

        _write_generate_index_script(
            stack_name=self.stack_name,
            region=portal_config.region,
        )


def _build_basic_auth_function_code(username: str, password: str) -> str:
    expected_auth_header = "Basic " + base64.b64encode(
        f"{username}:{password}".encode("utf-8")
    ).decode("ascii")

    # Hardcoded shared credentials are used only because this project explicitly
    # requires Basic Auth with one static username/password. This is not ideal
    # secrets handling for real production systems.
    username_json = json.dumps(username)
    password_json = json.dumps(password)
    expected_auth_header_json = json.dumps(expected_auth_header)

    return f"""function handler(event) {{
  var request = event.request;
  var authHeader = request.headers.authorization && request.headers.authorization.value;

  // Hardcoded shared credentials are acceptable only because this project
  // explicitly requires one simple shared password. This is not ideal
  // production secrets handling.
  var configuredUsername = {username_json};
  var configuredPassword = {password_json};
  var expectedAuthHeader = {expected_auth_header_json};

  if (configuredUsername && configuredPassword && authHeader === expectedAuthHeader) {{
    return request;
  }}

  return {{
    statusCode: 401,
    statusDescription: "Unauthorized",
    headers: {{
      "www-authenticate": {{ value: 'Basic realm="Restricted"' }},
      "cache-control": {{ value: "no-store" }}
    }}
  }};
}}
"""


def _write_generate_index_script(*, stack_name: str, region: str) -> None:
    domain_query = "Stacks[0].Outputs[?OutputKey=='DistributionDomainName'].OutputValue | [0]"
    distribution_id_query = "Stacks[0].Outputs[?OutputKey=='DistributionId'].OutputValue | [0]"
    domain_command = _build_stack_output_command(stack_name, region, domain_query)
    distribution_id_command = _build_stack_output_command(
        stack_name,
        region,
        distribution_id_query,
    )

    script_body = f"""#!/usr/bin/env bash
set -euo pipefail

cloudfront_domain="$({domain_command})"
distribution_id="$({distribution_id_command})"

if [[ -z "${{cloudfront_domain}}" || "${{cloudfront_domain}}" == "None" ]]; then
  echo "Could not resolve DistributionDomainName from stack outputs for {stack_name} in {region}." >&2
  exit 1
fi

if [[ -z "${{distribution_id}}" || "${{distribution_id}}" == "None" ]]; then
  echo "Could not resolve DistributionId from stack outputs for {stack_name} in {region}." >&2
  exit 1
fi

python3 generate_index.py \\
  --cloudfront-domain "${{cloudfront_domain}}" \\
  --distribution-id "${{distribution_id}}" \\
  --invalidate
"""

    GENERATE_INDEX_SCRIPT_PATH.write_text(script_body, encoding="utf-8")
    GENERATE_INDEX_SCRIPT_PATH.chmod(0o755)


def _build_stack_output_command(stack_name: str, region: str, query: str) -> str:
    return (
        "aws cloudformation describe-stacks "
        f"--stack-name {shlex.quote(stack_name)} "
        f"--region {shlex.quote(region)} "
        f"--query {shlex.quote(query)} "
        "--output text"
    )
