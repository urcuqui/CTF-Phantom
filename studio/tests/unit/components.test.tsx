import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { JsonView } from "@/components/ui/JsonView";
import { RateValue } from "@/components/ui/Rate";
import { ErrorState } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/Badge";
import { ApiError } from "@/services/api";

describe("untrusted content", () => {
  it("renders hostile strings as inert text", () => {
    const hostile = { message: '<script>window.pwned=1</script><img src=x onerror="alert(1)"><a href="javascript:alert(1)">x</a>' };
    const { container } = render(<JsonView value={hostile} label="data" />);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("a")).toBeNull();
    expect(screen.getByLabelText("data")).toHaveTextContent("<script>window.pwned=1</script>");
    expect((window as unknown as { pwned?: number }).pwned).toBeUndefined();
  });
});

describe("rates", () => {
  it("shows unknown for a missing rate and undefined for an empty denominator", () => {
    const { rerender } = render(<RateValue rate={null} />);
    expect(screen.getByText("—")).toBeInTheDocument();
    rerender(<RateValue rate={{ k: 0, n: 0, rate: null, ci95: null }} />);
    expect(screen.getByText("undefined")).toBeInTheDocument();
    expect(screen.queryByText(/0\.0%/)).toBeNull();
    rerender(<RateValue rate={{ k: 1, n: 4, rate: 0.25, ci95: [0.05, 0.7] }} />);
    expect(screen.getByText("25.0%")).toBeInTheDocument();
    expect(screen.getByText(/95% CI \[5\.0%, 70\.0%\]/)).toBeInTheDocument();
  });
});

describe("states", () => {
  it("shows the API's public message and code", () => {
    render(<ErrorState error={new ApiError(404, "not_found", "experiment not found")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("experiment not found");
    expect(screen.getByRole("alert")).toHaveTextContent("not_found · HTTP 404");
  });

  it("hides internal details of unexpected errors", () => {
    render(<ErrorState error={new Error("/Users/secret/path Traceback")} />);
    expect(screen.getByRole("alert")).not.toHaveTextContent("Traceback");
  });

  it("status badges carry text, not colour alone", () => {
    render(<StatusBadge kind="acceptance" value={null} fallback="unavailable" />);
    expect(screen.getByText("unavailable")).toBeInTheDocument();
  });
});
