import { useNavigate, useParams } from "react-router-dom";
import { motion } from "framer-motion";
import {
  useComposeAll,
  useComposeJob,
  useStoryboardPreview,
} from "@/hooks/queries";
import { Button, Card, ErrorText } from "@/components/ui";
import { ProcessAssetGroups } from "@/components/ProcessAssets";

// 合成台：自动加载该集已审批分镜镜头，一键批量合成，无需手填镜号与台词。
export function ComposePage() {
  const { runId = "" } = useParams();
  const navigate = useNavigate();
  const preview = useStoryboardPreview(runId);
  const composeAll = useComposeAll(runId);

  const result = composeAll.data;
  const board = preview.data;
  const canCompose = !!board && board.shot_count > 0;
  // 合成成功后按 job 拉取已落库的过程资产，刷新页面也能持续展示。
  const jobDetail = useComposeJob(result?.job_id);

  return (
    <div className="space-y-6">
      <button
        onClick={() => navigate(`/runs/${runId}`)}
        className="text-sm text-text-mid hover:text-cyan"
      >
        ← 返回导演台
      </button>
      <h1 className="font-display text-2xl">合成 · 首映厅</h1>

      <Card className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-display text-lg">待合成分镜</h2>
          {board && (
            <span className="text-sm text-text-mid">
              共 {board.shot_count} 个镜头 · 总时长{" "}
              {board.total_duration_sec.toFixed(1)}s
            </span>
          )}
        </div>

        {preview.isLoading && (
          <p className="text-sm text-text-mid">正在加载分镜镜头…</p>
        )}
        {preview.isError && (
          <p className="text-sm text-rose">
            暂无可合成的分镜，请先完成并通过「分镜脚本」阶段。
          </p>
        )}

        {board && board.shots.length > 0 && (
          <div className="max-h-96 overflow-y-auto rounded-lg border border-border">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-base text-text-mid">
                <tr>
                  <th className="px-3 py-2 font-medium">镜号</th>
                  <th className="px-3 py-2 font-medium">景别</th>
                  <th className="px-3 py-2 font-medium">画面</th>
                  <th className="px-3 py-2 font-medium">角色</th>
                  <th className="px-3 py-2 font-medium">台词</th>
                  <th className="px-3 py-2 font-medium">时长</th>
                </tr>
              </thead>
              <tbody>
                {board.shots.map((shot) => (
                  <tr
                    key={shot.shot_id}
                    className="border-t border-border/60"
                  >
                    <td className="px-3 py-2 text-text-mid">
                      {shot.shot_index}
                    </td>
                    <td className="px-3 py-2 text-text-mid">
                      {shot.shot_size}
                    </td>
                    <td className="px-3 py-2 text-text-hi">
                      {shot.description || "—"}
                    </td>
                    <td className="px-3 py-2 text-text-mid">
                      {shot.character || "—"}
                    </td>
                    <td className="px-3 py-2 text-text-hi">
                      {shot.dialogue || "—"}
                    </td>
                    <td className="px-3 py-2 text-text-mid">
                      {shot.duration_sec}s
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center gap-3">
          <Button
            onClick={() => composeAll.mutate()}
            disabled={composeAll.isPending || !canCompose}
          >
            {composeAll.isPending ? "批量合成中…" : "一键批量合成"}
          </Button>
          <ErrorText error={composeAll.error} />
        </div>
      </Card>

      {result && (
        <motion.div
          initial={{ opacity: 0, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.6 }}
        >
          <Card className="border-cyan/40">
            <h2 className="font-display text-lg text-cyan">合成结果</h2>
            <dl className="mt-3 space-y-1 text-sm">
              <Row k="任务" v={result.job_id} />
              <Row k="状态" v={result.status} />
              <Row k="尝试次数" v={String(result.attempts)} />
              {result.final_video && (
                <Row
                  k="成片"
                  v={`v${result.final_video.version} · ${result.final_video.duration_sec}s`}
                />
              )}
              {result.error_message && (
                <Row k="错误" v={result.error_message} />
              )}
            </dl>

            {result.logs && result.logs.length > 0 && (
              <div className="mt-5">
                <h3 className="mb-3 text-sm font-medium text-text-mid">
                  合成过程日志
                </h3>
                <ol className="space-y-3">
                  {result.logs.map((log, i) => {
                    const failed = log.status === "failed";
                    return (
                      <li key={i} className="flex gap-3">
                        <span
                          className={`mt-1 h-2 w-2 shrink-0 rounded-full ${
                            failed ? "bg-rose" : "bg-cyan"
                          }`}
                        />
                        <div className="flex-1">
                          <div className="flex items-center justify-between">
                            <span
                              className={`text-sm font-medium ${
                                failed ? "text-rose" : "text-text-hi"
                              }`}
                            >
                              {log.title}
                            </span>
                            <span className="text-xs uppercase text-text-mid">
                              {log.step}
                            </span>
                          </div>
                          <p className="mt-0.5 break-all text-xs text-text-mid">
                            {log.detail}
                          </p>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </div>
            )}

            {jobDetail.data && jobDetail.data.artifacts.length > 0 && (
              <div className="mt-5 border-t border-border/60 pt-4">
                <h3 className="mb-3 text-sm font-medium text-text-mid">
                  过程资产
                </h3>
                <ProcessAssetGroups artifacts={jobDetail.data.artifacts} />
              </div>
            )}
          </Card>
        </motion.div>
      )}
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-text-mid">{k}</dt>
      <dd className="text-text-hi">{v}</dd>
    </div>
  );
}
