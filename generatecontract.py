from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt
from langchain_core.prompts import PromptTemplate
from langgraph.checkpoint.memory import InMemorySaver
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Annotated, List, Union
from schemas import Matter, View, SignatureBlock
import uuid
from ContractEnums import ContractCategory, Status

load_dotenv()



class ContractState(BaseModel):
    lawyer: Annotated[str, Field(min_length=1, max_length=50, description="name of lawyer drafting contract")]
    client: Annotated[str, Field(min_length=1, max_length=50, description="name of the client for the current contract")]
    matter: Annotated[Union[Matter, str], Field(description="The detail description of the clients case and need for a secure and optimal contract")]
    contract: Annotated[str, Field(description="generated a professional and effective contract for the matter")] | None = None
    category: Annotated[ContractCategory, Field(description="the category of contract we can use as a reusable template")] | None = None
    contract_type: Annotated[str, Field(description="the contract_type we can use for a reusable template")] | None = None
    revisions: Annotated[int, Field(default=0)]
    contract_code: Annotated[dict[str, str], Field(description="the document componenet code written in react using the react-pdf library returning a dictionary with the view key and a list of sections for the vallue")] | None = None
    adjustments: Annotated[List[str], Field(description="a list to define the adjustments to make on a contract if revisions are needed also used to track adjustments", default=[])]
    status: Annotated[Status, Field(description="Human acceptence of the contract")]

class InputState(BaseModel):
    lawyer: Annotated[str, Field(min_length=1, max_length=50, description="name of lawyer drafting contract")]
    client: Annotated[str, Field(min_length=1, max_length=50, description="name of the client for the current contract")]
    matter: Annotated[Union[Matter, str], Field(description="The detail description of the clients case and need for a secure and optimal contract")]
    revisions: Annotated[int, Field(default=0, le=3)]
    adjustments: Annotated[List[str], Field(description="a list to define the adjustments to make on a contract if revisions are needed also used to track adjustments", default=[])]
    status: Annotated[Status, Field(description="Human acceptence of the contract")]


class ContractGeneratorAgent:
    
    def __init__(self, lawyer, client, matter, llm, prompt_template, types, checkpointer):
        self.lawyer = lawyer
        self.client = client
        self.matter = matter
        self.llm = llm
        self.types = types
        self.prompt_template = prompt_template
        builder = StateGraph(state_schema=ContractState, input_schema=InputState)
        builder.add_node('categorize', self._define_contract_category)
        builder.set_entry_point('categorize')
        builder.add_node('contract_type', self._define_contract_type)
        builder.add_node('contract_writer', self._generate_contract)
        builder.add_node('contract_validator', self._validate_contract)
        builder.add_node('contract_renderer', self._contract_renderer)
        self.graph = builder.compile(checkpointer=checkpointer)
   
        
    def new_config(self):
        return {"configurable": {"thread_id": str(uuid.uuid4())}}

    async def _define_contract_category(self, state):
        class OutPutSchema(BaseModel):
            category: Annotated[ContractCategory, Field(description="the single enum category")]

        prompt = """choose the category for the contract based on this client matter {matter} using one of these values 
                    [Business & Commercial, Employment & HR, Real Estate, Finance & Lending, Corporate & Governance, 
                    Intellectual Property & Technology, Healthcare & Life Sciences, Construction & Engineering, Entertainment, Media & Creative, Government & Public Sector
                    ,Dispute Resolution & Settlement, Personal & Family]"""
        
        input_prompt = self.prompt_template.from_template(prompt)
        chain = input_prompt | self.llm.with_structured_output(OutPutSchema)
        result = await chain.ainvoke({'matter': state.matter})
        
        state.category = str(result.category)
    
        return Command(
            goto='contract_type',
            update=state
            )
    
    async def _define_contract_type(self, state):
        class OutPutSchema(BaseModel):
            contract_type: Annotated[str, Field(description="a chosen type of contract out of the contract category")]
        prompt = """choose a type for the contract based on this client matter {matter} using one of these
                    types {types} """
        input_prompt = self.prompt_template.from_template(prompt)
        chain = input_prompt | self.llm.with_structured_output(OutPutSchema)
        state.contract_type = (await chain.ainvoke({'matter': state.matter, 'types': self.types[state.category]})).contract_type
        return Command(
            goto='contract_writer',
            update=state
        )
    
    async def _generate_contract(self, state):
        class OutputSchema(BaseModel):
            contract: Annotated[str, Field(description="a professional fool proof and advantageous contract for our client")]
        
        prompt = """ You are a expert senior contracts lawyer skilled at drafting fool proof contracts for your client
                    with precision, future proofing, clarity, consistency and negotiation awareness.
                    Your job is to draft a contract for the lawyer {lawyer} and there client {client} 
                    act as the lawyer, read the client matter: {matter} now write out a contract carefully looking through the matter fields
                    and making it bullet proof and advantageous based on the fields like 'purpose' and other requirements
                    write this contract like it will be presented to the client and the other parties, make sure it is presentable,
                     write an official contract

                    

                    if provided make adjustments using revision:
                    {revision}
                """ 
        input_prompt = self.prompt_template.from_template(prompt)
        chain = input_prompt | self.llm.with_structured_output(OutputSchema)
        result = (await chain.ainvoke({'lawyer': state.lawyer, 'client': state.client, 'matter': state.matter, 'revision': state.adjustments[-1] if len(state.adjustments) > 0 else ""})).contract
        print(result)
        state.contract = result
        return Command(
            goto="contract_validator",
            update=state
        )

    async def _validate_contract(self, state):
        
        payload = {"action": "review_contract", "draft": state.contract}
        review = interrupt(payload)

        review = review
        if review['revision'] == 'no':
            return Command(goto="contract_renderer", update={**state.model_dump(), 'matter': state.matter.model_dump(), 'status': Status.APPROVED})
        return Command(goto='contract_writer', update={
                **state.model_dump(),
                "status": Status.DECLINED,
                "revisions": state.revisions + 1,
                "adjustments": [*state.adjustments, str(review['revision'])]
            })
    
    async def _contract_renderer(self, state):
        class OutputSchema(BaseModel):
            header: Annotated[View, Field(description="the title or heading of the contract")]
            body: Annotated[List[View], Field(max_length=5, description="the body of the contract represented by the View component in react-pdf")]
            signatures: Annotated[List[SignatureBlock], Field(description="a list of signature objects representing all the parties involved and there roles")]

        prompt = """You are a contracts formatter. Convert the CONTRACT below into a compact, React-PDF–ready JSON object that matches this schema exactly:

                SCHEMA (types, required fields):
                - header: View
                - body: View[]  (max length 5)
                - signatures: SignatureBlock[]

                Where:
                - View = 
                                                        
                    "heading": string | null,           // section title or null
                    "paragraphs": string[]              // plain text; each item becomes a <Text> node
                

                - SignatureBlock = 
                    "party_role": string,               // e.g., "Seller", "Buyer", "Provider", "Customer"
                    "name": string,                     // legal name to appear on signature line
                   

                OUTPUT FORMAT:
                - Return ONLY a single top-level JSON object with keys: "header", "body", "signatures".
                - Do NOT include markdown, code fences, comments, or extra keys.
                - Use plain ASCII double quotes for all JSON keys and strings.

                CONTENT GUIDELINES:
                - Use professional contract style. Full sentences. No placeholders like "[TBD]" unless truly unknown.
                - Do NOT number lines. If you add clause numbers, number at the clause/section level only (e.g., "1. Definitions").
                - Keep paragraphs reasonably short so they render cleanly in <Text>.
                - No HTML/Markdown. Pure text only inside strings.
                - Keep the entire contract inside up to 5 Views in "body". If there are many clauses, group them into logical sections so that there are at most 5 sections (Views). Each View can contain multiple paragraphs.
                - The "header" View should include the agreement title in "heading" (e.g., "Purchase Agreement") and a few metadata lines in "paragraphs" (e.g., Effective Date, Parties, Governing Law).
                - "signatures" must include one block per signing party with sensible labels ("By:", "Name/Title:").

                MAPPING HINTS (if present in contract text):
                - Effective date → put in header.paragraphs (e.g., "Effective Date: 2025-09-22")
                - Parties/roles → header.paragraphs and signatures list
                - Governing law / venue → header.paragraphs or a "Miscellaneous" section
                - Payment/price/consideration → its own section in body
                - Confidentiality / IP / Liability / Termination → their own sections or grouped

                VALIDATION RULES:
                - "body" must be an array with length 1..5
                - Every View must have: id (string), heading (string|null), paragraphs (string[])
                - Every SignatureBlock must have the 5 fields listed above
                - No nulls inside "paragraphs" array

                CONTRACT:
                {contract}

                Return ONLY the JSON object.
                """
        
        prompt = self.prompt_template.from_template(prompt)
        
        chain = prompt | self.llm.with_structured_output(OutputSchema)
        result = (await chain.ainvoke({"contract": state.contract}))
        return Command(
            goto='validate_renderer',
            update={**state.model_dump(), 'contract_code': result}
        )
    
    async def _validate_contract_renderer(self, state):
        pass
    
    def initial_state(self) -> ContractState:
        return {
            "lawyer": self.lawyer,
            "client": self.client,
            "matter": self.matter,
            "status": Status.DRAFT,
            "adjustments": [],
            "revisions": 0,
        }
  
    

    



