export const navClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-1.5 text-sm ${isActive ? "bg-emerald-100 text-emerald-900" : "text-stone-600"}`;
