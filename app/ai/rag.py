"""Retrieval-Augmented Generation (RAG) pipeline combining ChromaDB + live MySQL verification."""

import re
from decimal import Decimal
from app.ai.llm import OllamaLLMService
from app.ai.product_service import (
    get_active_coupons_live,
    get_all_products_live,
    get_customer_orders_live,
    get_recommended_products_live,
    search_products_live,
    verify_products_live,
)
from app.ai.vector_store import ProductVectorStore

_STOPWORDS = {
    "i", "me", "my", "need", "want", "find", "show", "suggest", "recommend",
    "give", "some", "a", "an", "the", "for", "under", "below", "less", "than",
    "above", "over", "between", "rs", "inr", "rupees", "price", "cost", "cheap",
    "cheaper", "cheapest", "best", "good", "product", "products", "item", "items",
    "is", "are", "this", "that", "available", "stock", "in", "of", "and", "or",
    "with", "compare", "comparison", "vs", "versus", "which", "one", "tell",
    "about", "details", "specs", "specifications", "please", "can", "you", "have",
    "do", "any", "what", "how", "much", "haya", "mart", "enna", "iruka", "kulla",
    "sollunga", "venum", "la", "ku", "ah", "panni", "kodu",
}

_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|hii|helo|vanakkam|namaste|good\s+(?:morning|afternoon|evening)|thanks|thank\s+you|ok|okay)[!.\s]*$",
    re.IGNORECASE,
)


class ShoppingRAGPipeline:
    """Orchestrates vector retrieval, live MySQL verification, and Gemini/Ollama answer generation."""

    def __init__(
        self,
        vector_store: ProductVectorStore,
        llm_service: OllamaLLMService,
        top_k: int = 5,
    ):
        self.vector_store = vector_store
        self.llm_service = llm_service
        self.top_k = top_k

    @staticmethod
    def _extract_budget(message: str) -> tuple[Decimal | None, Decimal | None]:
        """Parse budget ceilings/floors such as 'under ₹2,000' or '2000 kulla'."""
        cleaned = message.replace(",", "").replace("₹", " ")
        max_price = None
        min_price = None

        m_under = re.search(
            r"(?:under|below|less\s+than|within|budget(?:\s+of)?|upto|up\s+to|max)\s*(\d+(?:\.\d+)?)",
            cleaned,
            re.IGNORECASE,
        )
        if not m_under:
            m_under = re.search(r"(\d+(?:\.\d+)?)\s*(?:kulla|ku\s+kulla|below|under)", cleaned, re.IGNORECASE)
        if m_under:
            max_price = Decimal(m_under.group(1))

        m_over = re.search(
            r"(?:above|over|more\s+than|min|minimum)\s*(\d+(?:\.\d+)?)",
            cleaned,
            re.IGNORECASE,
        )
        if m_over:
            min_price = Decimal(m_over.group(1))

        return min_price, max_price

    @staticmethod
    def _extract_keywords(message: str) -> list[str]:
        tokens = re.findall(r"[a-zA-Z0-9-]+", message.lower())
        terms = []
        for t in tokens:
            if t in _STOPWORDS or t.isdigit() or len(t) < 2:
                continue
            terms.append(t)
        return terms[:6]

    @staticmethod
    def _detect_intents(message: str) -> dict:
        low = message.lower()
        return {
            "greeting": bool(_GREETING_RE.match(message)),
            "compare": any(w in low for w in ("compare", "vs", "versus", "cheaper", "difference", "better")),
            "stock": any(w in low for w in ("available", "availability", "stock", "out of stock", "iruka")),
            "coupon": any(w in low for w in ("coupon", "coupons", "promo", "discount", "offer", "code")),
            "order": any(w in low for w in ("order", "track", "tracking", "delivery", "shipment", "invoice", "hm-")),
            "faq": any(w in low for w in ("shipping", "return", "refund", "warranty", "payment", "razorpay", "upi", "cod", "gst", "tax", "policy")),
            "recommend_tag": (
                "featured" if any(w in low for w in ("best seller", "bestseller", "top rated", "featured")) else
                "trending" if "trending" in low else
                "new" if any(w in low for w in ("new arrival", "latest", "new drop")) else
                "deals" if any(w in low for w in ("best deal", "top deal", "biggest discount")) else
                None
            ),
            "product_ask": any(
                w in low
                for w in (
                    "product", "suggest", "recommend", "best", "top", "trending", "featured", "new arrival",
                    "deal", "gift", "setup", "travel", "under", "below", "kulla", "buy", "price",
                    "cost", "headphone", "earbud", "watch", "keyboard", "mouse", "hub", "bag",
                    "tote", "backpack", "jacket", "lamp", "light", "mic", "speaker", "charger",
                    "power", "cable", "case", "tablet", "stylus", "tripod", "camera", "gimbal",
                    "scale", "purifier", "sunglass", "shoe", "runner", "espresso", "ssd", "stand",
                    "webcam", "ring", "band", "glass", "mat", "dac", "amp", "monitor", "strip",
                )
            ),
        }

    def ensure_indexed(self) -> None:
        if self.vector_store.count() == 0:
            self.vector_store.reindex_all_products()

    def _retrieve_verified_products(self, message: str, intents: dict) -> list[dict]:
        """Combine ChromaDB vector hits and live SQL queries when the message asks about products."""
        if intents["greeting"]:
            return []

        min_price, max_price = self._extract_budget(message)
        keywords = self._extract_keywords(message)

        # Skip product retrieval for pure policy/coupon/order questions without product keywords
        if (intents["faq"] or intents["coupon"] or intents["order"]) and not intents["product_ask"] and max_price is None and min_price is None:
            return []

        if intents.get("recommend_tag") and max_price is None and min_price is None:
            tag_hits = get_recommended_products_live(tag=intents["recommend_tag"], limit=self.top_k)
            if tag_hits:
                return tag_hits

        self.ensure_indexed()

        vector_hits = self.vector_store.similarity_search(message, top_k=self.top_k + 3)
        vector_ids = [h["product_id"] for h in vector_hits]
        verified_vector_products = verify_products_live(vector_ids)

        if max_price is not None:
            verified_vector_products = [
                p for p in verified_vector_products if Decimal(str(p["final_price"])) <= max_price
            ]
        if min_price is not None:
            verified_vector_products = [
                p for p in verified_vector_products if Decimal(str(p["final_price"])) >= min_price
            ]

        sql_products = search_products_live(
            keyword_terms=keywords if keywords else None,
            max_price=max_price,
            min_price=min_price,
            in_stock_only=False,
            limit=self.top_k,
        )

        if not sql_products and (max_price is not None or min_price is not None) and keywords:
            sql_products = search_products_live(
                keyword_terms=None,
                max_price=max_price,
                min_price=min_price,
                in_stock_only=False,
                limit=self.top_k,
            )

        merged: list[dict] = []
        seen: set[int] = set()
        if max_price is not None or min_price is not None:
            primary = sql_products + verified_vector_products
        elif sql_products and keywords:
            primary = sql_products + [p for p in verified_vector_products if p["id"] not in {x["id"] for x in sql_products}]
        else:
            primary = verified_vector_products + sql_products

        for prod in primary:
            if prod["id"] not in seen:
                seen.add(prod["id"])
                merged.append(prod)
            if len(merged) >= self.top_k:
                break
        return merged

    @staticmethod
    def _format_context(
        products: list[dict],
        all_products: list[dict],
        coupons: list[dict],
        orders: list[dict],
        is_customer_logged_in: bool,
    ) -> str:
        sections = []

        if products:
            lines = ["TOP MATCHING DETAILED PRODUCTS FROM MYSQL:"]
            for idx, p in enumerate(products, start=1):
                stock_text = f"In Stock ({p['stock']} units)" if p["in_stock"] else "Out of Stock"
                lines.append(
                    f"{idx}. {p['name']} (SKU: {p['sku']} | Brand: {p['brand']} | Category: {p['category']})\n"
                    f"   - Original Price: ₹{p['price']:,.2f} | Discount: {p['discount_percentage']:.0f}% | "
                    f"Final Price: ₹{p['final_price']:,.2f}\n"
                    f"   - Availability: {stock_text} | Rating: {p['rating_avg']:.1f}/5 ({p['review_count']} reviews)\n"
                    f"   - Link: {p['url']}\n"
                    f"   - Details: {p['short_description']} {p['description']}"
                )
            sections.append("\n".join(lines))

        if all_products:
            cat_lines = ["FULL VERIFIED LIVE CATALOG INDEX (40 PRODUCTS FROM MYSQL):"]
            for p in all_products:
                st = f"In Stock:{p['stock']}" if p["in_stock"] else "Out of Stock"
                badges = []
                if p.get("is_featured"):
                    badges.append("Featured")
                if p.get("is_trending"):
                    badges.append("Trending")
                if p.get("is_new_arrival"):
                    badges.append("New")
                b_str = f" [{','.join(badges)}]" if badges else ""
                cat_lines.append(
                    f"- {p['name']} | {p['category']}{b_str} | ₹{p['final_price']:,.2f} ({p['discount_percentage']:.0f}% off) | ★{p['rating_avg']:.1f} | {st} | {p['url']}"
                )
            sections.append("\n".join(cat_lines))

        if coupons:
            c_lines = ["ACTIVE VERIFIED COUPONS:"]
            for c in coupons:
                cap = f" (max discount ₹{c['max_discount_amount']:,.0f})" if c["max_discount_amount"] else ""
                c_lines.append(
                    f"- Code: {c['code']} — {c['discount_percentage']:.0f}% OFF on min order ₹{c['min_order_amount']:,.0f}{cap}, valid until {c['expiry_date']}. {c['description']}"
                )
            sections.append("\n".join(c_lines))

        if is_customer_logged_in:
            if orders:
                o_lines = ["AUTHORIZED CUSTOMER ORDER CONTEXT (Logged-in Customer Only):"]
                for o in orders:
                    o_lines.append(
                        f"- Order {o['order_number']} ({o['created_at']}): Status={o['status']}, "
                        f"Payment={o['payment_method']} ({o['payment_status']}), Total=₹{o['total_amount']:,.2f}, "
                        f"Items: {', '.join(o['items'])}. Details: {o['url']}"
                    )
                sections.append("\n".join(o_lines))
            else:
                sections.append("AUTHORIZED CUSTOMER ORDER CONTEXT: This customer currently has no orders.")
        else:
            sections.append("AUTHORIZED CUSTOMER ORDER CONTEXT: Visitor is not signed in as a customer.")

        return "\n\n".join(sections)

    @staticmethod
    def _extract_mentioned_products(
        reply_text: str,
        all_products: list[dict],
        fallback_products: list[dict],
        max_price: Decimal | None,
    ) -> list[dict]:
        """Match product cards to items actually mentioned in Gemini's reply so irrelevant cards never appear."""
        low_reply = (reply_text or "").lower()
        mentioned: list[dict] = []
        seen: set[int] = set()

        for p in all_products:
            if p["name"].lower() in low_reply or p["url"].lower() in low_reply:
                if max_price is not None and Decimal(str(p["final_price"])) > max_price:
                    continue
                if p["id"] not in seen:
                    seen.add(p["id"])
                    mentioned.append(p)

        if mentioned:
            return mentioned[:4]
        return fallback_products[:4]

    @staticmethod
    def _build_grounded_fallback_reply(
        message: str,
        intents: dict,
        products: list[dict],
        coupons: list[dict],
        orders: list[dict],
        is_customer_logged_in: bool,
        min_price: Decimal | None,
        max_price: Decimal | None,
    ) -> str:
        """Deterministic RAG + MySQL grounded reply when Gemini and Ollama are offline."""
        parts: list[str] = []

        if intents["greeting"]:
            return (
                "Hello! Welcome to **HAYA MART**. I'm your AI Shopping Assistant.\n\n"
                "Ask me to find accessories by budget, compare products, check live stock, explain active coupons, or help track your orders!"
            )

        if intents["order"]:
            if not is_customer_logged_in:
                parts.append(
                    "To view your personal order status or tracking details, please sign in with your customer account at `/login` and visit **My Orders** (`/my-orders`)."
                )
            elif orders:
                parts.append("**Your Recent Orders:**")
                for o in orders:
                    parts.append(
                        f"- **{o['order_number']}** ({o['created_at']}) — Status: **{o['status']}** | "
                        f"Payment: {o['payment_method']} ({o['payment_status']}) | Total: **₹{o['total_amount']:,.2f}**"
                    )
            else:
                parts.append("You haven't placed any orders yet. Explore our catalog at `/products` to get started!")

        if intents["coupon"] and coupons:
            parts.append("**Active HAYA MART Coupons:**")
            for c in coupons:
                parts.append(
                    f"- **`{c['code']}`** — **{c['discount_percentage']:.0f}% OFF** on orders ₹{c['min_order_amount']:,.0f}+ (valid until {c['expiry_date']})"
                )

        if intents["faq"]:
            parts.append(
                "**Store Policies & Payments:**\n"
                "- **Shipping:** Free Express Shipping on orders ₹999+ (₹79 below ₹999), dispatched within 48 hours.\n"
                "- **Payments:** Online Payment via **UPI QR Code / Razorpay** (Cards, UPI, NetBanking) and **Cash on Delivery (COD)**.\n"
                "- **Warranty & Replacement:** 7-day easy replacement and 1-year HAYA warranty on electronics."
            )

        if intents["compare"] and len(products) >= 2:
            p1, p2 = products[0], products[1]
            cheaper = p1 if p1["final_price"] <= p2["final_price"] else p2
            diff = abs(p1["final_price"] - p2["final_price"])
            parts.append(
                f"**Product Comparison:**\n"
                f"- **{p1['name']}**: **₹{p1['final_price']:,.2f}** ({p1['discount_percentage']:.0f}% off) — "
                f"{'In Stock (' + str(p1['stock']) + ')' if p1['in_stock'] else 'Out of Stock'} | Rating: {p1['rating_avg']:.1f}/5\n"
                f"- **{p2['name']}**: **₹{p2['final_price']:,.2f}** ({p2['discount_percentage']:.0f}% off) — "
                f"{'In Stock (' + str(p2['stock']) + ')' if p2['in_stock'] else 'Out of Stock'} | Rating: {p2['rating_avg']:.1f}/5\n\n"
                f"**{cheaper['name']}** is cheaper by **₹{diff:,.2f}**."
            )
        elif products:
            if max_price is not None:
                parts.append(f"Here are matching verified products under **₹{max_price:,.0f}**:")
            elif intents["stock"]:
                parts.append("Here is the live stock availability from our catalog:")
            else:
                parts.append("Here are matching products from **HAYA MART**:")

            for p in products:
                stock_lbl = f"In Stock ({p['stock']} units)" if p["in_stock"] else "Out of Stock"
                parts.append(
                    f"- **{p['name']}** ({p['category']}) — **₹{p['final_price']:,.2f}** "
                    f"(MRP ₹{p['price']:,.0f}, {p['discount_percentage']:.0f}% off) | {stock_lbl}"
                )
        elif not parts:
            budget_note = f" under ₹{max_price:,.0f}" if max_price is not None else ""
            parts.append(
                f"I couldn't find an exact matching product{budget_note} in our current HAYA MART catalog. "
                "Try browsing `/products` or asking about our headphones, smartwatches, mechanical keyboards, USB-C hubs, chargers, bags, or creator gear!"
            )

        return "\n\n".join(parts)

    def answer(self, user_message: str, current_user=None, history: list[dict] | None = None) -> dict:
        """Run complete RAG retrieval + live MySQL verification + Gemini/Ollama answer."""
        intents = self._detect_intents(user_message)
        min_price, max_price = self._extract_budget(user_message)

        all_products = get_all_products_live()
        products = self._retrieve_verified_products(user_message, intents)
        coupons = get_active_coupons_live()

        is_customer = bool(
            current_user
            and getattr(current_user, "is_authenticated", False)
            and not getattr(current_user, "is_admin", False)
        )
        order_match = re.search(r"HM-[A-Z0-9]+", user_message, re.IGNORECASE)
        order_hint = order_match.group(0).upper() if order_match else None
        orders = get_customer_orders_live(current_user, order_number_hint=order_hint) if (is_customer and intents["order"]) else []

        store_context = self._format_context(products, all_products, coupons, orders, is_customer)
        history_lines = []
        for turn in (history or [])[-4:]:
            role = "Customer" if turn.get("role") == "user" else "Assistant"
            content = str(turn.get("content") or "")[:300]
            if content:
                history_lines.append(f"{role}: {content}")

        llm_reply, provider_used, llm_error = self.llm_service.generate(
            user_message=user_message,
            store_context=store_context,
            history_text="\n".join(history_lines),
        )

        if llm_reply:
            reply_text = llm_reply
            source = provider_used
            selected_products = self._extract_mentioned_products(
                reply_text=reply_text,
                all_products=all_products,
                fallback_products=products if (intents["product_ask"] or max_price is not None or min_price is not None) else [],
                max_price=max_price,
            )
        else:
            reply_text = self._build_grounded_fallback_reply(
                message=user_message,
                intents=intents,
                products=products,
                coupons=coupons,
                orders=orders,
                is_customer_logged_in=is_customer,
                min_price=min_price,
                max_price=max_price,
            )
            source = "rag-grounded"
            selected_products = products[:4]

        compact_products = [
            {
                "id": p["id"],
                "name": p["name"],
                "category": p["category"],
                "price": p["price"],
                "discount_percentage": p["discount_percentage"],
                "final_price": p["final_price"],
                "stock": p["stock"],
                "in_stock": p["in_stock"],
                "image_url": p["image_url"],
                "url": p["url"],
            }
            for p in selected_products[:4]
        ]

        return {
            "reply": reply_text,
            "products": compact_products,
            "source": source,
            "llm_error": llm_error if source == "rag-grounded" else None,
        }
