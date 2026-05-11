import os
import argparse
from typing import List, Optional
from pathlib import Path
from .core import (
    DocumentParser, RequirementExtractor, ComplianceChecker,
    CollusionDetector, ReportGenerator, RiskAssessor
)
from .models import (
    Document, Requirement, ComplianceReviewReport,
    CollusionDetectionReport, ReviewReport
)


class BidReviewSystem:
    def __init__(self):
        self.parser = DocumentParser()
        self.extractor = RequirementExtractor()
        self.checker = ComplianceChecker()
        self.detector = CollusionDetector()
        self.report_generator = ReportGenerator()
        self.risk_assessor = RiskAssessor()

    def review_compliance(
        self,
        tender_file: str,
        bid_file: str,
        output_dir: str = "./output",
        progress_callback=None
    ) -> ComplianceReviewReport:
        if progress_callback:
            progress_callback("开始解析招标文件", 0, 100)

        tender_doc = self.parser.parse(tender_file, progress_callback)

        if progress_callback:
            progress_callback("开始提取招标要求", 30, 100)

        requirements = self.extractor.extract(tender_doc, progress_callback)

        if progress_callback:
            progress_callback("开始解析投标文件", 50, 100)

        bid_doc = self.parser.parse(bid_file, progress_callback)

        if progress_callback:
            progress_callback("开始AI审查", 60, 100)

        report = self.checker.check_compliance(
            tender_doc, bid_doc, requirements, progress_callback
        )

        os.makedirs(output_dir, exist_ok=True)
        base_name = Path(bid_file).stem
        self.report_generator.generate_compliance_report(
            report,
            os.path.join(output_dir, f"{base_name}_compliance_report.md")
        )

        if progress_callback:
            progress_callback("报告生成完成", 100, 100)

        return report

    def detect_collusion(
        self,
        bid_files: List[str],
        output_dir: str = "./output",
        progress_callback=None
    ) -> CollusionDetectionReport:
        if len(bid_files) < 2:
            raise ValueError("串标检测需要至少2份投标文件")

        documents = []
        for i, file_path in enumerate(bid_files):
            if progress_callback:
                progress_callback(f"解析投标文件 {i+1}/{len(bid_files)}", i * 30 // len(bid_files), 100)
            doc = self.parser.parse(file_path)
            documents.append(doc)

        if progress_callback:
            progress_callback("开始串标分析", 40, 100)

        report = self.detector.detect(documents, progress_callback)

        os.makedirs(output_dir, exist_ok=True)
        self.report_generator.generate_collusion_report(
            report,
            os.path.join(output_dir, "collusion_detection_report.md")
        )

        if progress_callback:
            progress_callback("报告生成完成", 100, 100)

        return report

    def full_review(
        self,
        tender_file: str,
        bid_files: List[str],
        output_dir: str = "./output",
        progress_callback=None
    ) -> ReviewReport:
        compliance_report = None
        collusion_report = None

        if tender_file and len(bid_files) == 1:
            if progress_callback:
                progress_callback("开始符合性审查", 0, 50)
            compliance_report = self.review_compliance(
                tender_file, bid_files[0], output_dir, progress_callback
            )
            progress_val = 50
        else:
            progress_val = 50

        if len(bid_files) >= 2:
            if progress_callback:
                progress_callback("开始串标检测", progress_val, 100)
            collusion_report = self.detect_collusion(bid_files, output_dir, progress_callback)

        overall_report = self.risk_assessor.assess_overall_risk(
            compliance_report, collusion_report
        )

        os.makedirs(output_dir, exist_ok=True)
        overall_report.compliance_report = compliance_report
        overall_report.collusion_report = collusion_report

        self.report_generator.generate_combined_report(
            overall_report,
            os.path.join(output_dir, "full_review_report.md")
        )

        return overall_report

    def review_from_directory(
        self,
        input_dir: str,
        output_dir: str = "./output",
        progress_callback=None
    ) -> dict:
        input_path = Path(input_dir)
        all_files = list(input_path.glob("**/*"))
        supported_exts = {'.pdf', '.docx', '.txt'}

        files = [f for f in all_files if f.is_file() and f.suffix.lower() in supported_exts]

        tender_files = [f for f in files if '招标' in f.name or 'tender' in f.name.lower()]
        bid_files = [f for f in files if '投标' in f.name or 'bid' in f.name.lower()]

        if not tender_files or not bid_files:
            tender_files = [files[0]] if files else []
            bid_files = files[1:] if len(files) > 1 else []

        results = {}

        if tender_files and bid_files:
            if progress_callback:
                progress_callback("开始符合性审查", 0, 50)
            compliance_report = self.review_compliance(
                str(tender_files[0]),
                str(bid_files[0]),
                output_dir,
                progress_callback
            )
            results['compliance_report'] = compliance_report

        if len(bid_files) >= 2:
            if progress_callback:
                progress_callback("开始串标检测", 50, 100)
            collusion_report = self.detect_collusion(
                [str(f) for f in bid_files],
                output_dir,
                progress_callback
            )
            results['collusion_report'] = collusion_report

        if results:
            overall_report = self.risk_assessor.assess_overall_risk(
                results.get('compliance_report'),
                results.get('collusion_report')
            )
            results['overall_report'] = overall_report

        return results


def main():
    parser = argparse.ArgumentParser(description="招投标文件智能审查系统")
    parser.add_argument("--mode", choices=["compliance", "collusion", "full"],
                        default="full", help="审查模式")
    parser.add_argument("--tender", type=str, help="招标文件路径")
    parser.add_argument("--bids", nargs="+", type=str, help="投标文件路径")
    parser.add_argument("--input-dir", type=str, help="输入目录（自动识别文件）")
    parser.add_argument("--output", type=str, default="./output", help="输出目录")

    args = parser.parse_args()

    def progress_callback(stage: str, current: int, total: int):
        percentage = (current / total * 100) if total > 0 else 0
        logger.info(f"[{stage}] {current}/{total} ({percentage:.1f}%)")

    system = BidReviewSystem()

    if args.input_dir:
        results = system.review_from_directory(
            args.input_dir,
            args.output,
            progress_callback
        )
        logger.info(f"\n审查完成！报告已保存至: {args.output}")
        if 'overall_report' in results:
            logger.info(f"综合风险等级: {results['overall_report'].overall_risk_level.value}")
    else:
        if args.mode in ["compliance", "full"]:
            if not args.tender or not args.bids:
                logger.info("错误: 符合性审查需要 --tender 和 --bids 参数")
                return
            report = system.review_compliance(
                args.tender,
                args.bids[0],
                args.output,
                progress_callback
            )
            logger.info(f"\n符合性审查完成！")
            logger.info(f"总要求项数: {report.total_requirements}")
            logger.info(f"报告已保存至: {args.output}")

        if args.mode in ["collusion", "full"]:
            if not args.bids or len(args.bids) < 2:
                logger.info("警告: 串标检测需要至少2份投标文件")
                return
            report = system.detect_collusion(
                args.bids,
                args.output,
                progress_callback
            )
            logger.info(f"\n串标检测完成！")
            logger.info(f"分析投标对数: {report.total_pairs}")
            logger.info(f"高风险对数: {report.risk_distribution.get('高风险', 0)}")
            logger.info(f"报告已保存至: {args.output}")


if __name__ == "__main__":
    main()