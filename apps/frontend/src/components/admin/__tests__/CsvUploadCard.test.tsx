import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { CsvUploadCard } from "../CsvUploadCard";

describe("CsvUploadCard", () => {
  it("renders with title and schema hint", () => {
    render(
      <CsvUploadCard
        title="Test CSV"
        endpoint="/api/test"
        schemaHint={<div data-testid="schema-hint">hint</div>}
        onUpload={vi.fn()}
      />
    );
    expect(screen.getByText("Test CSV")).toBeDefined();
    expect(screen.getByTestId("schema-hint")).toBeDefined();
    expect(screen.getByRole("button", { name: /upload csv/i })).toBeDisabled();
  });

  it("shows error for file > 5MB", () => {
    render(
      <CsvUploadCard
        title="Test CSV"
        endpoint="/api/test"
        schemaHint="hint"
        onUpload={vi.fn()}
      />
    );

    const fileInput = screen.getByDisplayValue("");
    const file = new File(["a".repeat(6 * 1024 * 1024)], "large.csv", { type: "text/csv" });
    
    // @ts-ignore
    Object.defineProperty(fileInput, "files", {
      value: [file]
    });
    
    fireEvent.change(fileInput);
    
    expect(screen.getByText("File size exceeds 5MB limit.")).toBeDefined();
    expect(screen.getByRole("button", { name: /upload csv/i })).toBeDisabled();
  });

  it("calls onUpload when valid file is selected", async () => {
    const onUpload = vi.fn().mockResolvedValue({
      inserted: 1,
      updated: 2,
      skipped: 3,
      errors: []
    });

    render(
      <CsvUploadCard
        title="Test CSV"
        endpoint="/api/test"
        schemaHint="hint"
        onUpload={onUpload}
      />
    );

    const fileInput = screen.getByDisplayValue("");
    const file = new File(["dummy,csv\n1,2"], "test.csv", { type: "text/csv" });
    
    // @ts-ignore
    Object.defineProperty(fileInput, "files", {
      value: [file]
    });
    
    fireEvent.change(fileInput);
    
    const uploadButton = screen.getByRole("button", { name: /upload csv/i });
    expect(uploadButton).not.toBeDisabled();
    
    fireEvent.click(uploadButton);
    
    expect(onUpload).toHaveBeenCalledWith(file);
    
    await waitFor(() => {
      expect(screen.getByText("1")).toBeDefined(); // inserted
      expect(screen.getByText("2")).toBeDefined(); // updated
      expect(screen.getByText("3")).toBeDefined(); // skipped
      expect(screen.getByText("0")).toBeDefined(); // errors
    });
  });
});
