import { Component, type ReactNode } from "react";

/** Without this, a failure while drawing any screen leaves a blank page. */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="mx-auto max-w-md space-y-3 p-8 text-center">
        <p className="font-semibold">This screen could not be shown.</p>
        <p className="text-sm text-stone-600">
          Reloading usually helps, for example after the application has been updated.
        </p>
        <button
          type="button"
          className="rounded-md bg-emerald-700 px-3 py-2 text-sm font-medium text-white"
          onClick={() => window.location.reload()}
        >
          Reload
        </button>
      </div>
    );
  }
}
