import { API_BASE_URL, ApiError, apiRequest } from "@/services/api-client";
import type {
  FileContentResponse,
  IngestionJob,
  RepositorySnapshot,
  TreeNode,
} from "@/types/ingestion";

export const ingestionService = {
  startGitHub(
    projectId: string,
    payload: { repository_url: string; branch?: string }
  ): Promise<IngestionJob> {
    return apiRequest<IngestionJob>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/ingestions/github`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  uploadZipWithProgress(
    projectId: string,
    file: File,
    onProgress: (percent: number) => void
  ): Promise<IngestionJob> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open(
        "POST",
        `${API_BASE_URL}/api/v1/projects/${encodeURIComponent(projectId)}/ingestions/zip`
      );
      xhr.withCredentials = true;

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && event.total > 0) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };

      xhr.onload = () => {
        try {
          const parsed = JSON.parse(xhr.responseText || "{}");
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(parsed as IngestionJob);
          } else {
            const msg =
              parsed?.error?.message ?? `Upload failed with status ${xhr.status}.`;
            reject(new ApiError(msg, xhr.status, parsed?.error?.code));
          }
        } catch {
          reject(new ApiError("Unexpected response from upload endpoint.", xhr.status));
        }
      };

      xhr.onerror = () => {
        reject(new ApiError("Network error while uploading ZIP archive.", 0, "network_error"));
      };

      const form = new FormData();
      form.append("file", file);
      xhr.send(form);
    });
  },

  getJob(jobId: string): Promise<IngestionJob> {
    return apiRequest<IngestionJob>(`/api/v1/ingestions/${encodeURIComponent(jobId)}`);
  },

  listProjectJobs(projectId: string): Promise<IngestionJob[]> {
    return apiRequest<IngestionJob[]>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/ingestions`
    );
  },

  cancelJob(jobId: string): Promise<IngestionJob> {
    return apiRequest<IngestionJob>(
      `/api/v1/ingestions/${encodeURIComponent(jobId)}/cancel`,
      { method: "POST" }
    );
  },

  retryJob(jobId: string): Promise<IngestionJob> {
    return apiRequest<IngestionJob>(
      `/api/v1/ingestions/${encodeURIComponent(jobId)}/retry`,
      { method: "POST" }
    );
  },

  listSnapshots(projectId: string): Promise<RepositorySnapshot[]> {
    return apiRequest<RepositorySnapshot[]>(
      `/api/v1/projects/${encodeURIComponent(projectId)}/snapshots`
    );
  },

  getTree(snapshotId: string): Promise<TreeNode[]> {
    return apiRequest<TreeNode[]>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/tree`
    );
  },

  getFileContent(snapshotId: string, fileId: string): Promise<FileContentResponse> {
    return apiRequest<FileContentResponse>(
      `/api/v1/snapshots/${encodeURIComponent(snapshotId)}/files/${encodeURIComponent(fileId)}/content`
    );
  },
};
