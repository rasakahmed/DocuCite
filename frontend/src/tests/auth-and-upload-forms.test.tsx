import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { LoginForm } from "@/components/auth/login-form";
import { RegisterForm } from "@/components/auth/register-form";
import { UploadDropzone } from "@/components/documents/upload-dropzone";

describe("LoginForm validation", () => {
  it("blocks invalid email and empty password, then submits valid credentials", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(<LoginForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Email"), "invalid-email");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Password is required.")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Email"));
    await user.type(screen.getByLabelText("Email"), "researcher@university.edu");
    await user.type(screen.getByLabelText("Password"), "StrongPass!234");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledTimes(1);
    });
    expect(onSubmit.mock.calls[0][0]).toEqual({
      email: "researcher@university.edu",
      password: "StrongPass!234",
    });
  });
});

describe("RegisterForm validation", () => {
  it("enforces minimum password length and password confirmation match", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();

    render(<RegisterForm onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Full name"), "Ada Lovelace");
    await user.type(screen.getByLabelText("Email"), "ada@computing.org");
    await user.type(screen.getByLabelText("Password"), "short");
    await user.type(screen.getByLabelText("Confirm password"), "mismatch");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByText("Password must be at least 8 characters.")
    ).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Password"));
    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(screen.getByLabelText("Password"), "AnalyticalEngine88");
    await user.type(screen.getByLabelText("Confirm password"), "DifferentEngine99");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("Passwords do not match.")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });
});

describe("UploadDropzone validation and multi-file submission", () => {
  it("rejects unsupported extensions and uploads valid PDF/TXT files with collection scope", async () => {
    const user = userEvent.setup();
    const onUpload = vi.fn().mockResolvedValue(undefined);

    render(
      <UploadDropzone
        collections={[
          {
            id: "col-1",
            name: "AI Papers",
            description: null,
            document_count: 0,
            ready_document_count: 0,
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          },
        ]}
        isUploading={false}
        onUpload={onUpload}
      />
    );

    const fileInput = screen.getByLabelText("Select PDF or TXT files");

    // 1. Reject .exe file
    const badFile = new File(["MZ"], "installer.exe", {
      type: "application/octet-stream",
    });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Only .pdf and .txt files are allowed"
    );

    // 2. Accept multi-file .pdf + .txt and submit with collection scope
    const pdfFile = new File(["%PDF-1.7 sample"], "attention.pdf", {
      type: "application/pdf",
    });
    const txtFile = new File(["notes content"], "notes.txt", {
      type: "text/plain",
    });
    fireEvent.change(fileInput, { target: { files: [pdfFile, txtFile] } });

    expect(await screen.findByText(/attention\.pdf/)).toBeInTheDocument();
    expect(screen.getByText(/notes\.txt/)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Add to collection (optional)"), "col-1");
    await user.click(screen.getByRole("button", { name: "Upload 2 files" }));

    await waitFor(() => {
      expect(onUpload).toHaveBeenCalledWith([pdfFile, txtFile], "col-1");
    });
  });
});
