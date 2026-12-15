import { Link } from "react-router";
import { PhantomLogo } from "@/components/brand/PhantomLogo";

export function NotFoundPage() {
  return (
    <div className="flex flex-col items-center gap-3 py-20 text-center">
      <PhantomLogo size={56} />
      <h1 className="text-xl font-semibold">Page not found</h1>
      <p className="text-sm text-fg-2">There is nothing recorded at this address.</p>
      <Link to="/" className="text-sm text-phantom-fg hover:underline">Back to the overview</Link>
    </div>
  );
}
