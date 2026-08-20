"use strict";

Object.defineProperty(exports, "__esModule", { value: true });
exports.MinioAdminApi = void 0;

class MinioAdminApi {
  name = "minioAdminApi";
  displayName = "MinIO Admin";
  documentationUrl = "https://min.io/docs/minio/linux/reference/minio-mc-admin.html";
  properties = [
    {
      displayName: "Admin Endpoint",
      name: "endpoint",
      type: "string",
      default: "http://common-minio:9000",
      placeholder: "http://common-minio:9000",
      required: true,
    },
    {
      displayName: "Application Endpoint",
      name: "applicationEndpoint",
      type: "string",
      default: "http://common-minio:9000",
      description: "Endpoint stored in the project Infisical secrets",
      required: true,
    },
    {
      displayName: "Access Key",
      name: "accessKey",
      type: "string",
      default: "",
      required: true,
    },
    {
      displayName: "Secret Key",
      name: "secretKey",
      type: "string",
      typeOptions: { password: true },
      default: "",
      required: true,
    },
    {
      displayName: "Ignore TLS Errors",
      name: "insecure",
      type: "boolean",
      default: false,
    },
  ];
}

exports.MinioAdminApi = MinioAdminApi;
