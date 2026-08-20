"use strict";

Object.defineProperty(exports, "__esModule", { value: true });
exports.MinioProjectProvisioner = void 0;

const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { NodeOperationError } = require("n8n-workflow");

const MC_PATH = "/files/bin/mc";

function runMc(args, credentials, tempDir) {
  const commandArgs = [...args, "--config-dir", tempDir, "--json", "--no-color"];
  if (credentials.insecure) commandArgs.push("--insecure");

  const result = spawnSync(MC_PATH, commandArgs, {
    encoding: "utf8",
    timeout: 30000,
    env: { ...process.env, MC_DISABLE_PAGER: "1", MC_QUIET: "1" },
  });

  if (result.error) throw result.error;
  if (result.status !== 0) {
    let message = "MinIO command failed";
    try {
      const parsed = JSON.parse(String(result.stderr || result.stdout).trim().split("\n").pop());
      message = parsed.error?.message || parsed.error?.cause?.message || message;
    } catch {}
    throw new Error(message);
  }
}

class MinioProjectProvisioner {
  description = {
    displayName: "MinIO Project Provisioner",
    name: "minioProjectProvisioner",
    group: ["transform"],
    version: 1,
    description: "Create a MinIO bucket and a bucket-scoped service access key",
    defaults: { name: "MinIO Project Provisioner" },
    inputs: ["main"],
    outputs: ["main"],
    credentials: [{ name: "minioAdminApi", required: true }],
    properties: [
      {
        displayName: "Bucket Name",
        name: "bucketName",
        type: "string",
        default: "",
        required: true,
      },
      {
        displayName: "Access Key Name",
        name: "accessKeyName",
        type: "string",
        default: "",
        description: "Friendly label only; generated access key remains random",
      },
    ],
  };

  async execute() {
    const items = this.getInputData();
    const output = [];

    for (let itemIndex = 0; itemIndex < items.length; itemIndex++) {
      const credentials = await this.getCredentials("minioAdminApi");
      const bucketName = String(this.getNodeParameter("bucketName", itemIndex)).trim();
      const accessKeyName = String(this.getNodeParameter("accessKeyName", itemIndex, bucketName)).trim() || bucketName;

      if (!/^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$/.test(bucketName) || bucketName.includes("..") || /^\d+\.\d+\.\d+\.\d+$/.test(bucketName)) {
        throw new NodeOperationError(this.getNode(), "Invalid S3 bucket name", { itemIndex });
      }

      const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "n8n-minio-"));
      const policyPath = path.join(tempDir, "policy.json");
      const accessKey = crypto.randomBytes(15).toString("hex").slice(0, 20).toUpperCase();
      const secretKey = crypto.randomBytes(30).toString("base64").replaceAll("/", "+").slice(0, 40);

      const policy = {
        Version: "2012-10-17",
        Statement: [
          {
            Effect: "Allow",
            Action: ["s3:GetBucketLocation", "s3:ListBucket", "s3:ListBucketMultipartUploads"],
            Resource: [`arn:aws:s3:::${bucketName}`],
          },
          {
            Effect: "Allow",
            Action: ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"],
            Resource: [`arn:aws:s3:::${bucketName}/*`],
          },
        ],
      };

      try {
        fs.writeFileSync(policyPath, JSON.stringify(policy), { mode: 0o600 });
        runMc(["alias", "set", "provisioner", String(credentials.endpoint), String(credentials.accessKey), String(credentials.secretKey), "--api", "S3v4", "--path", "on"], credentials, tempDir);
        runMc(["mb", "--ignore-existing", `provisioner/${bucketName}`], credentials, tempDir);
        runMc([
          "admin", "accesskey", "create", "provisioner/",
          "--access-key", accessKey,
          "--secret-key", secretKey,
          "--policy", policyPath,
          "--name", accessKeyName,
          "--description", `Bucket-scoped key for ${bucketName}; managed by n8n`,
        ], credentials, tempDir);

        output.push({
          json: {
            endpoint: String(credentials.applicationEndpoint),
            bucket: bucketName,
            accessKey,
            secretKey,
          },
          pairedItem: { item: itemIndex },
        });
      } catch (error) {
        throw new NodeOperationError(this.getNode(), error, { itemIndex });
      } finally {
        fs.rmSync(tempDir, { recursive: true, force: true });
      }
    }

    return [output];
  }
}

exports.MinioProjectProvisioner = MinioProjectProvisioner;
