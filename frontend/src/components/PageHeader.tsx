/**
 * Page title with an optional action. `thumbAction` is for the page's main "add" button: on a
 * phone it floats above the bottom tabs, in thumb reach, instead of sitting in the top-right
 * corner; on desktop it stays beside the title. One DOM node, so nothing is rendered twice.
 */
export function PageHeader({
  title, action, thumbAction = false,
}: { title: string; action?: React.ReactNode; thumbAction?: boolean }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="page-title">{title}</h1>
      {action && thumbAction ? (
        <div
          data-testid="thumb-action"
          className="fixed inset-x-4 bottom-[calc(76px+env(safe-area-inset-bottom))] z-[500] [&>*]:w-full [&>*]:shadow-lg md:static md:inset-auto md:z-auto md:[&>*]:w-auto md:[&>*]:shadow-none"
        >
          {action}
        </div>
      ) : (
        action
      )}
    </div>
  )
}
