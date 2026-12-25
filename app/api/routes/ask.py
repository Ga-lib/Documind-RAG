"""Authenticated document question-answering endpoint."""
from fastapi import APIRouter,Depends,HTTPException
from app.api.dependencies import get_qa_service
from app.models.schemas import AskRequest,AskResponse
from app.database import DatabaseUnavailable
from app.services.user_qa_service import UserQAService
from app.utils.exceptions import LLMAPIError,LLMTimeoutError,RetrievalError
from app.utils.logger import get_logger
logger=get_logger(__name__)
router=APIRouter(tags=["Ask"])
@router.post("/ask",response_model=AskResponse)
def ask_question(request:AskRequest,service:UserQAService=Depends(get_qa_service)):
    try: answer,sources=service.ask(request.question,request.top_k,request.source_document_id)
    except (HTTPException,DatabaseUnavailable): raise
    except LLMTimeoutError as exc: raise HTTPException(504,exc.message) from exc
    except LLMAPIError as exc: raise HTTPException(502,exc.message) from exc
    except Exception as exc:
        logger.exception("Question answering failed")
        raise HTTPException(502,"Could not retrieve your documents or generate an answer.") from exc
    return AskResponse(question=request.question,answer=answer,sources=sources)
