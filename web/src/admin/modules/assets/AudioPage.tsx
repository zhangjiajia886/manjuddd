import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AudioLines, Search, Lock, FlaskConical } from "lucide-react";
import { artifactsApi } from "@/api/artifacts";
import { mediaUrl } from "@/api/client";
import { Button, Card, StatusPill } from "@/components/ui";
import {
  PageHeader,
  FormField,
  TextInput,
  ErrorState,
  EmptyState,
} from "@/admin/components";

// TTS/音频管理：按制品 ID 检视音频制品（试听 + 锁定）。
// 声纹依赖角色 API（缺口），此处聚焦制品试听与 TTS 测试入口。
export function AudioPage() {
  const [idInput, setIdInput] = useState("");

  const lookupMut = useMutation({
    mutationFn: (id: string) => artifactsApi.get(id),
  });
  const lockMut = useMutation({
    mutationFn: (id: string) => artifactsApi.lock(id),
    onSuccess: (a) => {
      lookupMut.mutate(a.id);
    },
  });

  const artifact = lookupMut.data;
  const isMedia = artifact?.uri?.startsWith("media://");
  const isLocked = artifact?.status?.toLowerCase().includes("lock");

  return (
    <div>
      <PageHeader
        title="TTS/音频管理"
        description="按制品 ID 检视音频制品 · 试听与锁定 · 声纹依赖角色 API（缺口）"
        badge={
          <span className="rounded-full border border-amber/40 bg-amber/10 px-2 py-0.5 text-[11px] text-amber">
            部分/只读
          </span>
        }
        actions={
          <Link to="/admin/model-tests">
            <Button variant="ghost">
              <FlaskConical size={14} /> TTS 测试
            </Button>
          </Link>
        }
      />

      <Card className="mb-4">
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <FormField label="音频制品 ID" required hint="artifact_id">
              <TextInput
                value={idInput}
                onChange={(e) => setIdInput(e.target.value)}
                placeholder="artifact_id"
                onKeyDown={(e) =>
                  e.key === "Enter" &&
                  idInput.trim() &&
                  lookupMut.mutate(idInput.trim())
                }
              />
            </FormField>
          </div>
          <Button
            onClick={() => idInput.trim() && lookupMut.mutate(idInput.trim())}
            disabled={lookupMut.isPending}
          >
            <Search size={14} /> 查询
          </Button>
        </div>
        {Boolean(lookupMut.error) && (
          <div className="mt-3">
            <ErrorState error={lookupMut.error} />
          </div>
        )}
      </Card>

      {!artifact ? (
        <EmptyState title="输入音频制品 ID 检视" />
      ) : (
        <Card>
          <div className="flex items-start justify-between">
            <div className="flex items-start gap-3">
              <AudioLines className="mt-0.5 text-gold" size={20} />
              <div>
                <div className="flex items-center gap-2">
                  <code className="text-sm text-text-hi">
                    {artifact.id.slice(0, 12)}
                  </code>
                  <StatusPill status={artifact.status} />
                  <span className="rounded border border-border px-1.5 py-0.5 text-[11px] text-text-mid">
                    {artifact.artifact_type}
                  </span>
                </div>
                <code className="mt-1 block text-[11px] text-text-low">
                  {artifact.uri}
                </code>
              </div>
            </div>
            <Button
              variant="ghost"
              onClick={() => lockMut.mutate(artifact.id)}
              disabled={lockMut.isPending || isLocked}
            >
              <Lock size={14} /> {isLocked ? "已锁定" : "锁定"}
            </Button>
          </div>

          {isMedia ? (
            <div className="mt-4">
              <audio
                controls
                src={mediaUrl(`/artifacts/${artifact.id}/content`)}
                className="w-full"
              />
            </div>
          ) : (
            <p className="mt-4 text-sm text-text-low">
              该制品非可播放媒体（uri 非 media://），无法试听。
            </p>
          )}
        </Card>
      )}
    </div>
  );
}
