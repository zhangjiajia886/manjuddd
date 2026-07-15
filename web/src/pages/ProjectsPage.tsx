import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";
import { useCreateProject, useNovels, useProjects } from "@/hooks/queries";
import { Button, Card, ErrorText, Field, Input } from "@/components/ui";

// 项目台：新建项目并进入详情。M1 朴素版，仅承载闭环主干。
export function ProjectsPage() {
  const navigate = useNavigate();
  const create = useCreateProject();
  const { data: novels } = useNovels();
  const { data: projects, isLoading } = useProjects();
  const [searchParams] = useSearchParams();
  const [form, setForm] = useState({
    title: "",
    genre: "",
    platform: "douyin",
    target_duration_sec: 90,
    total_episodes: 12,
    novel_id: searchParams.get("novel") ?? "",
  });

  const submit = () => {
    const { novel_id, ...rest } = form;
    create.mutate(
      {
        ...rest,
        aspect_ratio: "9:16",
        synopsis: "",
        novel_id: novel_id || null,
      },
      { onSuccess: (p) => navigate(`/projects/${p.id}`) },
    );
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="font-display text-2xl">项目台</h1>
        <p className="text-sm text-text-mid">从一个创意开始，开启一条数字生产线。</p>
      </div>

      <Card className="max-w-xl space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <Field label="标题">
            <Input
              value={form.title}
              placeholder="输入项目标题"
              onChange={(e) => setForm({ ...form, title: e.target.value })}
            />
          </Field>
          <Field label="题材">
            <Input
              value={form.genre}
              placeholder="如：都市悬疑"
              onChange={(e) => setForm({ ...form, genre: e.target.value })}
            />
          </Field>
          <Field label="平台">
            <Input
              value={form.platform}
              onChange={(e) => setForm({ ...form, platform: e.target.value })}
            />
          </Field>
          <Field label="单集时长(秒)">
            <Input
              type="number"
              value={form.target_duration_sec}
              onChange={(e) =>
                setForm({ ...form, target_duration_sec: Number(e.target.value) })
              }
            />
          </Field>
          <Field label="总集数">
            <Input
              type="number"
              value={form.total_episodes}
              onChange={(e) =>
                setForm({ ...form, total_episodes: Number(e.target.value) })
              }
            />
          </Field>
          <Field label="源小说（可选）">
            <select
              className="w-full rounded-lg border border-border bg-base px-3 py-2 text-sm text-text-hi outline-none focus:border-cyan/60"
              value={form.novel_id}
              onChange={(e) => setForm({ ...form, novel_id: e.target.value })}
            >
              <option value="">不关联小说</option>
              {(novels ?? []).map((n) => (
                <option key={n.id} value={n.id}>
                  {n.title}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="flex items-center gap-3">
          <Button
            onClick={submit}
            disabled={create.isPending || !form.title.trim() || !form.genre.trim()}
          >
            {create.isPending ? "创建中…" : "创建项目"}
          </Button>
          <ErrorText error={create.error} />
        </div>
      </Card>

      {isLoading && <p className="text-sm text-text-low">加载中…</p>}

      {projects && projects.length === 0 && (
        <p className="text-sm text-text-low">还没有项目，从上方表单创建第一个。</p>
      )}

      {projects && projects.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm text-text-mid">全部项目</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((p, i) => (
              <motion.div
                key={p.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.04 }}
              >
                <Card className="hover:border-cyan/50">
                  <button
                    onClick={() => navigate(`/projects/${p.id}`)}
                    className="w-full text-left"
                  >
                    <p className="font-display text-lg">{p.title}</p>
                    <p className="text-sm text-text-mid">
                      {p.genre} · {p.total_episodes} 集
                    </p>
                    {p.novel_title && (
                      <p className="mt-1 text-xs text-gold">
                        源小说：{p.novel_title}
                      </p>
                    )}
                  </button>
                </Card>
              </motion.div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
