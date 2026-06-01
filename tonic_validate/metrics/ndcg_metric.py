import logging
import math
from typing import Any, Dict, List, Tuple, Union

from tonic_validate.classes.llm_response import LLMResponse
from tonic_validate.metrics.metric import Metric, MetricRequirement
from tonic_validate.utils.metrics_util import parse_boolean_response
from tonic_validate.services.openai_service import OpenAIService
from tonic_validate.utils.llm_calls import (
    context_relevancy_call,
    context_relevancy_prompt,
)
from tonic_validate.services.litellm_service import LiteLLMService

logger = logging.getLogger()


class NDCGMetric(Metric):
    """Measures the ranking quality of retrieved contexts using NDCG.

    NDCG (Normalized Discounted Cumulative Gain) evaluates whether relevant
    contexts appear earlier in the retrieved context list. A score of 1.0
    means relevant contexts are optimally ranked (all relevant items first).
    A lower score means relevant items appear later than ideal.
    """

    name: str = "ndcg"
    prompt: str = context_relevancy_prompt()
    requirements = {MetricRequirement.QUESTION, MetricRequirement.LLM_CONTEXT}

    def __init__(self):
        pass

    def serialize_config(self):
        return {}

    @staticmethod
    def from_config(config: Dict[str, Any]) -> Metric:
        return NDCGMetric()

    async def score(
        self,
        llm_response: LLMResponse,
        llm_service: Union[LiteLLMService, OpenAIService],
    ) -> float:
        return (await self.calculate_metric(llm_response, llm_service))[0]

    async def calculate_metric(
        self,
        llm_response: LLMResponse,
        llm_service: Union[LiteLLMService, OpenAIService],
    ) -> Tuple[float, List[bool]]:
        if len(llm_response.llm_context_list) == 0:
            raise ValueError("No context provided, cannot calculate NDCG")

        relevance_list: List[bool] = []
        for context in llm_response.llm_context_list:
            relevance_response = await context_relevancy_call(
                llm_response.benchmark_item.question, context, llm_service
            )
            relevance_list.append(parse_boolean_response(relevance_response))

        score = self.compute_ndcg(relevance_list)
        return (score, relevance_list)

    @staticmethod
    def compute_ndcg(relevance_list: List[bool]) -> float:
        """Compute NDCG from a list of binary relevance values.

        Parameters
        ----------
        relevance_list : List[bool]
            Ordered list indicating whether each retrieved context is relevant.

        Returns
        -------
        float
            NDCG score between 0.0 and 1.0.
        """
        gains = [1.0 if r else 0.0 for r in relevance_list]

        # DCG: sum of gain_i / log2(i + 1) for 1-indexed positions
        dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))

        # IDCG: DCG of the ideal ranking (all relevant items first)
        ideal_gains = sorted(gains, reverse=True)
        idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal_gains))

        if idcg == 0.0:
            return 0.0

        return dcg / idcg
