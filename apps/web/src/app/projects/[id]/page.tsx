import { IdeWorkspace } from "@/components/workspace/IdeWorkspace";

export default async function ProjectWorkspacePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <IdeWorkspace projectId={id} />;
}
