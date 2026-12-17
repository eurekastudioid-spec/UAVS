import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { cn } from "@satset/ui";

export const inputClass =
  "h-10 w-full rounded-xl border border-studio-600 bg-studio-950/70 px-3 text-sm text-studio-100 outline-none transition-colors placeholder:text-studio-500 focus:border-sky-400/70 focus:ring-2 focus:ring-sky-400/20 disabled:cursor-not-allowed disabled:opacity-60";

export const textareaClass =
  "min-h-[84px] w-full resize-y rounded-xl border border-studio-600 bg-studio-950/70 px-3 py-2.5 text-sm leading-relaxed text-studio-100 outline-none transition-colors placeholder:text-studio-500 focus:border-sky-400/70 focus:ring-2 focus:ring-sky-400/20 disabled:cursor-not-allowed disabled:opacity-60";

export function Field({
  label,
  htmlFor,
  hint,
  error,
  children,
  className,
}: {
  label: string;
  htmlFor?: string;
  hint?: ReactNode;
  error?: string | null;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("min-w-0", className)}>
      <label htmlFor={htmlFor} className="text-xs font-semibold uppercase tracking-wide text-studio-300">
        {label}
      </label>
      <div className="mt-1.5">{children}</div>
      {error ? (
        <p role="alert" className="mt-1.5 text-xs leading-relaxed text-rose-300">
          {error}
        </p>
      ) : hint ? (
        <p className="mt-1.5 text-xs leading-relaxed text-studio-400">{hint}</p>
      ) : null}
    </div>
  );
}

export function TextInput({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(inputClass, className)} {...props} />;
}

export function TextArea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cn(textareaClass, className)} {...props} />;
}

export function SelectInput({ className, children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn(inputClass, "appearance-none pr-8", className)} {...props}>
      {children}
    </select>
  );
}

/** Number input that keeps "empty" visible while editing invalid values (NaN is rejected by Zod). */
export function NumberInput({
  value,
  onChange,
  className,
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  value: number;
  onChange: (value: number) => void;
}) {
  return (
    <input
      {...props}
      type="number"
      inputMode="numeric"
      value={Number.isFinite(value) ? String(value) : ""}
      onChange={(event) => {
        const raw = event.target.value;
        onChange(raw === "" ? Number.NaN : Number(raw));
      }}
      className={cn(inputClass, "font-mono", className)}
    />
  );
}

/** Optional number input: an empty field means "not set" (null). */
export function OptionalNumberInput({
  value,
  onChange,
  className,
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  value: number | null;
  onChange: (value: number | null) => void;
}) {
  return (
    <input
      {...props}
      type="number"
      inputMode="numeric"
      value={value === null || !Number.isFinite(value) ? "" : String(value)}
      onChange={(event) => {
        const raw = event.target.value;
        onChange(raw === "" ? null : Number(raw));
      }}
      className={cn(inputClass, "font-mono", className)}
    />
  );
}

export function CheckboxField({
  id,
  label,
  description,
  checked,
  onChange,
  disabled,
}: {
  id: string;
  label: string;
  description?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label
      htmlFor={id}
      className={cn(
        "flex cursor-pointer items-start gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 transition-colors hover:border-sky-400/40",
        disabled && "cursor-not-allowed opacity-60",
      )}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
        className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer rounded border-studio-500 bg-studio-950 accent-sky-400"
      />
      <span className="min-w-0">
        <span className="block text-sm font-medium text-studio-100">{label}</span>
        {description ? (
          <span className="mt-0.5 block text-xs leading-relaxed text-studio-400">{description}</span>
        ) : null}
      </span>
    </label>
  );
}
