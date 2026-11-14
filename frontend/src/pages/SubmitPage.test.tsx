import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError } from "../api/client";
import { makeJob } from "../test/factories";
import { checkUrl, SubmitPage } from "./SubmitPage";

function setup(startAnalysis = vi.fn().mockResolvedValue(makeJob())) {
  const onStarted = vi.fn();
  render(<SubmitPage startAnalysis={startAnalysis} onStarted={onStarted} onDemo={vi.fn()} />);
  return { startAnalysis, onStarted, user: userEvent.setup() };
}

describe("checkUrl", () => {
  it("http/https 전체 주소만 받는다", () => {
    expect(checkUrl("https://shop.example.com/p/1")).toBeNull();
    expect(checkUrl("  ")).not.toBeNull();
    expect(checkUrl("shop.example.com")).not.toBeNull();
    expect(checkUrl("ftp://shop.example.com")).toContain("http");
  });
});

describe("SubmitPage", () => {
  it("올바른 URL이면 분석을 시작하고 작업을 넘긴다", async () => {
    const { startAnalysis, onStarted, user } = setup();
    await user.type(screen.getByLabelText("상품 상세페이지 URL"), " https://shop.example.com/p/1 ");
    await user.click(screen.getByRole("button", { name: "분석 시작" }));
    expect(startAnalysis).toHaveBeenCalledWith("https://shop.example.com/p/1");
    expect(onStarted).toHaveBeenCalledWith(makeJob());
  });

  it("형식이 틀리면 요청하지 않고 안내한다", async () => {
    const { startAnalysis, user } = setup();
    await user.type(screen.getByLabelText("상품 상세페이지 URL"), "not a url");
    await user.click(screen.getByRole("button", { name: "분석 시작" }));
    expect(startAnalysis).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("URL 형식이 올바르지 않습니다");
  });

  it("서버가 거부하면 그 메시지를 보여주고 다시 입력할 수 있다", async () => {
    const { user } = setup(vi.fn().mockRejectedValue(new ApiError(400, "사설 IP는 분석할 수 없습니다.")));
    await user.type(screen.getByLabelText("상품 상세페이지 URL"), "https://10.0.0.1/");
    await user.click(screen.getByRole("button", { name: "분석 시작" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("사설 IP는 분석할 수 없습니다.");
    expect(screen.getByRole("button", { name: "분석 시작" })).toBeEnabled();
  });

  it("예시 글자 수를 주면 깔때기 그림과 예시 리포트 링크를 보여준다", async () => {
    const onDemo = vi.fn();
    const example = { rendered_text_chars: 12480, raw_text_chars: 5310, converted_chars: 4620, webfetch_chars: 3980 };
    render(<SubmitPage startAnalysis={vi.fn()} onStarted={vi.fn()} onDemo={onDemo} example={example} />);
    const figure = screen.getByRole("figure");
    expect(figure).toHaveTextContent("에이전트가 읽는 글자");
    expect(figure).toHaveTextContent("3,980자");
    await userEvent.setup().click(screen.getByRole("link", { name: "예시 리포트 보기" }));
    expect(onDemo).toHaveBeenCalledOnce();
  });

  it("예시가 없으면 그림을 그리지 않는다", () => {
    setup();
    expect(screen.queryByRole("figure")).not.toBeInTheDocument();
  });
});
